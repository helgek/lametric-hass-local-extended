"""Read an app's settings page to describe its settings.

Every SKY app has a settings page (a JavaScript bundle the SKY serves) that the
LaMetric app shows. This module reads that page and finds:

- the settings it lets you change, with their labels;
- options of dropdowns, colour counts, settings of the hidden Debug tab;
- dependencies ("only shown while Move is on", "only with Background =
  Gradient"), from the conditions around each setting.

The page is parsed with a JavaScript parser (no code is run). Conditions that
are not understood, for example checks of the device's capabilities, are left
out and listed in ``Analysis.not_understood``; the setting then stays
available all the time.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

import esprima

from .effect_metadata import (
    KIND_CHOICE,
    KIND_CLOCK_ICON,
    KIND_COLOR_LIST,
    KIND_FLAG_LIST,
    KIND_GIF_LIST,
    KIND_GRADIENT,
    KIND_HEX_COLOR,
    KIND_HSV_COLOR,
    KIND_LIVE_CHOICE,
    KIND_LIVE_COLOR,
    KIND_LIVE_ITEM,
    KIND_MASK,
    KIND_PERCENT,
    KIND_RAW_NUMBER,
    KIND_SWITCH,
    EffectField,
    EffectMeta,
    FieldOption,
    _requirement_met,
)
from .js_runtime import JSError, PageCode
from .live_page import LiveField, LivePageError, PageArgs, discover

ANALYSIS_VERSION = 5  # raise when the analysis changes (stored results)

_HEX = re.compile(r"#[0-9a-fA-F]{6}")
_NUMBER = re.compile(r"-?\d+(\.\d+)?")
# Not settings of their own: the name, and the position (own entities)
_SKIP_FIELDS = frozenset(
    {"_title", "version", "rotate", "collisions", "hCenter", "vCenter"}
)
# Names around settings that are never settings themselves
_STATE_NAMES = frozenset({"this", "props", "state", "settings", "value", "e", "t"})
_SIZE_PROPS = frozenset({"length", "size"})


def _lookup(text: str, parts: list[str]) -> str | None:
    """Text of a nested translation key, inside its parent objects.

    The first (English) translations come first in the pages; a nested key
    ("settings_effect.color") is only looked up inside "settings_effect".
    """
    start = 0
    for part in parts[:-1]:
        match = re.compile(rf'"{re.escape(part)}":\{{').search(text, start)
        if match is None:
            return None
        start = match.end() - 1
        depth, end = 0, start
        while end < len(text):
            if text[end] == "{":
                depth += 1
            elif text[end] == "}":
                depth -= 1
                if depth == 0:
                    break
            end += 1
        text, start = text[start : end + 1], 0
    found = re.compile(rf'"{re.escape(parts[-1])}":"([^"]*)"').search(text, start)
    return found.group(1) if found else None


_NO_VALUE = object()


class _Node:
    """A condition rebuilt after deciding device checks (parser-node-like)."""

    def __init__(self, type_: str, **attrs: Any) -> None:
        self.type = type_
        self.range = (0, 0)
        for name, value in attrs.items():
            setattr(self, name, value)


def _humanize(key: str) -> str:
    """ "grad_pixel_base" -> "Grad pixel base"."""
    words = re.sub(r"([a-z])([A-Z])", r"\1 \2", key).replace("_", " ").split()
    return " ".join(words).capitalize() if words else key


# AST helpers -----------------------------------------------------------------


def _kids(node: Any) -> Iterator[Any]:
    for key, value in vars(node).items():
        if key in ("type", "range", "loc"):
            continue
        if isinstance(value, esprima.nodes.Node):
            yield value
        elif isinstance(value, list):
            yield from (v for v in value if isinstance(v, esprima.nodes.Node))


def _walk(root: Any) -> Iterator[tuple[Any, list[Any]]]:
    """Every node with its ancestors (root first, the node itself last)."""
    path: list[Any] = []
    stack: list[tuple[Any, int]] = [(root, 0)]
    while stack:
        node, depth = stack.pop()
        del path[depth:]
        path.append(node)
        yield node, path
        stack.extend((kid, depth + 1) for kid in reversed(list(_kids(node))))


def _is(node: Any, kind: str) -> bool:
    return node is not None and getattr(node, "type", None) == kind


def _string(node: Any) -> str | None:
    if _is(node, "Literal") and isinstance(node.value, str):
        return str(node.value)
    return None


def _prop_name(prop: Any) -> str | None:
    key: Any = getattr(prop, "key", None)
    if _is(key, "Identifier"):
        return str(key.name)
    return _string(key)


def _prop(obj: Any, name: str) -> Any:
    for prop in obj.properties or []:
        if _is(prop, "Property") and _prop_name(prop) == name:
            return prop.value
    return None


def _is_void(node: Any) -> bool:
    return _is(node, "UnaryExpression") and node.operator == "void"


def _is_nullish(node: Any) -> bool:
    return (_is(node, "Literal") and node.value is None and node.raw == "null") or (
        _is_void(node)
    )


def _is_null_check(node: Any) -> bool:
    return (
        _is(node, "BinaryExpression")
        and node.operator in ("===", "!==", "==", "!=")
        and (_is_nullish(node.left) or _is_nullish(node.right))
    )


def _unwrap(node: Any) -> Any:
    """Optional-chaining output ``null===(x=..)||void 0===x?void 0:x.key``."""
    while node is not None:
        if _is(node, "ConditionalExpression") and _is_void(node.consequent):
            node = node.alternate
        elif _is(node, "SequenceExpression"):
            node = node.expressions[-1]
        else:
            break
    return node


def _member_names(node: Any) -> list[str]:
    names: list[str] = []
    while _is(node, "MemberExpression") and not node.computed:
        names.insert(0, str(node.property.name))
        node = node.object
    if _is(node, "AssignmentExpression"):
        return _member_names(node.right) + names
    return names


def _split(node: Any, operator: str) -> list[Any]:
    if _is(node, "LogicalExpression") and node.operator == operator:
        return _split(node.left, operator) + _split(node.right, operator)
    return [node]


def _is_function(node: Any) -> bool:
    return getattr(node, "type", "") in (
        "FunctionExpression",
        "FunctionDeclaration",
        "ArrowFunctionExpression",
    )


_SOURCE_CALL = re.compile(
    r"""\.(triggerCommand|triggerAction|invokeAction|urlForResource)\(\s*["']([^"']+)["']"""
)


def page_sources(js: str) -> tuple[list[str], list[str]]:
    """App actions and app files a page asks for (read before running it)."""
    actions: set[str] = set()
    resources: set[str] = set()
    for call, arg in _SOURCE_CALL.findall(js):
        (resources if call == "urlForResource" else actions).add(arg)
    return sorted(actions), sorted(resources)


# Analysis ----------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class DeviceFacts:
    """What a settings page asks about the device it runs for.

    The pages of the LaMetric app check the device's capabilities
    ("text.rgb", "audio.out" from /api/v1/info), the screen type of the app
    instance ("screen", "frame", "freeform") and the size of the info screen
    (layout area "screen"). With these facts such checks are decided.
    """

    features: frozenset[str] = frozenset()
    model: str | None = None
    screen_type: str | None = None
    screen_width: int = 0

    @classmethod
    def from_device(
        cls,
        info: dict[str, Any] | None,
        layout: dict[str, Any] | None,
        screen_type: str | None,
    ) -> DeviceFacts:
        """Facts from /api/v1/info, /api/v1/layout and the app instance."""
        info = info or {}
        area = ((layout or {}).get("areas") or {}).get("screen") or {}
        pixelated = area.get("pixelated") or [{}]
        width = pixelated[0].get("width") if isinstance(pixelated[0], dict) else 0
        return cls(
            features=frozenset(str(f) for f in info.get("features") or []),
            model=info.get("model"),
            screen_type=screen_type or "freeform",
            screen_width=int(width or 0),
        )


@dataclass(slots=True)
class Analysis:
    """What the settings page describes."""

    fields: list[EffectField] = field(default_factory=list)
    not_understood: list[str] = field(default_factory=list)  # setting keys
    # settings the page never shows on this device (device checks)
    hidden: list[str] = field(default_factory=list)
    labels: dict[str, str] = field(default_factory=dict)  # of hidden settings
    # data the page loads while it runs: app actions and app files, and the
    # settings whose choices come from them ("flag": "action:settings.flags")
    actions: list[str] = field(default_factory=list)
    resources: list[str] = field(default_factory=list)
    options_from: dict[str, str] = field(default_factory=dict)
    # named gradients the page offers (fixed list in the page)
    presets: list[dict[str, Any]] = field(default_factory=list)
    # settings worked out by running the page (keys), and why it could not run
    live: list[str] = field(default_factory=list)
    live_error: str | None = None

    def as_meta(self, package: str, title: str) -> EffectMeta:
        """Metadata for building the effect's entities."""
        return EffectMeta(package=package, title=title, fields=tuple(self.fields))


class _Page:
    """One parsed settings page together with an app's current settings."""

    def __init__(
        self, js: str, settings: dict[str, Any], device: DeviceFacts | None = None
    ) -> None:
        self.js = js
        self.settings = settings
        self.device = device
        self.values: dict[str, Any] = {}
        self._collect(settings, "")
        self.paths = list(self.values)
        self.tree = esprima.parseScript(js, {"range": True})
        self.nodes = [node for node, _ in _walk(self.tree)]
        self._translations: dict[str, str] = {}
        self._declarators: dict[str, list[Any]] | None = None
        self.methods = self._find_methods() if device is not None else {}
        self.constants = self._find_constants() if device is not None else {}

    # hook-style settings ----------------------------------------------------------

    def hook_setting(self, name: str, use: int) -> str | None:
        """Setting behind a value/setter variable of a hook-style pair.

        ``i = g(n("min_duration"), 2), o = i[0], a = i[1]``: ``o`` and ``a``
        belong to "min_duration".
        """
        if self._declarators is None:
            self._declarators = {}
            for node in self.nodes:
                if _is(node, "VariableDeclarator") and _is(node.id, "Identifier"):
                    self._declarators.setdefault(node.id.name, []).append(node)
        if not name:
            return None
        pair: Any = self._nearest(name, use)
        init: Any = pair.init if pair is not None else None
        if not (
            _is(init, "MemberExpression")
            and init.computed
            and _is(init.property, "Literal")
            and init.property.value in (0, 1)
            and _is(init.object, "Identifier")
        ):
            return None
        source = self._nearest(init.object.name, pair.range[0] + 1)
        if source is None or source.init is None:
            return None
        for inner, _ in _walk(source.init):
            if (key := _string(inner)) in self.values:
                return key
        return None

    def declaration(self, name: str, use: int) -> Any:
        """``var name = ...`` closest before a use (minified names repeat)."""
        self.hook_setting("", use)  # builds the declaration index
        return self._nearest(name, use)

    def _nearest(self, name: str, use: int) -> Any:
        """The declaration of a (minified) name closest before a use."""
        best = None
        for node in (self._declarators or {}).get(name, []):
            if node.range[0] < use and (best is None or node.range[0] > best.range[0]):
                best = node
        return best

    # device checks -------------------------------------------------------------

    def _find_methods(self) -> dict[str, Any]:
        """Methods without arguments that return one expression.

        ``{key: "hasRGBText", value: function () { return ... }}`` and
        ``r.showFrameSettings = function () { return ... }``.
        """
        methods: dict[str, Any] = {}
        for node in self.nodes:
            name: Any = None
            body: Any = None
            if _is(node, "ObjectExpression"):
                name = _string(_prop(node, "key"))
                body = _prop(node, "value")
            elif _is(node, "AssignmentExpression") and _is(
                node.left, "MemberExpression"
            ):
                if not node.left.computed:
                    name, body = node.left.property.name, node.right
            if not name or not _is_function(body) or body.params:
                continue
            statements = getattr(body.body, "body", None)
            if (
                isinstance(statements, list)
                and len(statements) == 1
                and _is(statements[0], "ReturnStatement")
            ):
                methods.setdefault(name, statements[0].argument)
        return methods

    def _find_constants(self) -> dict[str, Any]:
        """Variables holding a string, e.g. Je = "LM 37X8"."""
        constants: dict[str, Any] = {}
        for node in self.nodes:
            if (
                _is(node, "VariableDeclarator")
                and _is(node.id, "Identifier")
                and _is(node.init, "Literal")
                and isinstance(node.init.value, str)
            ):
                constants.setdefault(node.id.name, node.init.value)
        return constants

    def _literal(self, node: Any) -> Any:
        if _is(node, "Literal"):
            return node.value
        if _is(node, "Identifier") and node.name in self.constants:
            return self.constants[node.name]
        return _NO_VALUE

    def simplify(self, node: Any, depth: int = 0) -> Any:
        """Decide device checks: True, False or the remaining condition."""
        if self.device is None or node is None or depth > 6:
            return node
        if _is(node, "SequenceExpression"):  # (a, b, c): the value of c
            return self.simplify(node.expressions[-1], depth)
        if _is(node, "Literal") and isinstance(node.value, bool):
            return node.value
        if _is(node, "UnaryExpression") and node.operator == "!":
            inner = self.simplify(node.argument, depth)
            if isinstance(inner, bool):
                return not inner
            return _Node("UnaryExpression", operator="!", argument=inner)
        if _is(node, "LogicalExpression") and node.operator in ("&&", "||"):
            left = self.simplify(node.left, depth)
            is_and = node.operator == "&&"
            if isinstance(left, bool):
                if left is not is_and:  # false && x, true || x
                    return left
                return self.simplify(node.right, depth)
            right = self.simplify(node.right, depth)
            if isinstance(right, bool):
                return left if right is is_and else right
            return _Node(
                "LogicalExpression", operator=node.operator, left=left, right=right
            )
        value = self._device_value(node, depth)
        return node if value is None else value

    def _device_value(self, node: Any, depth: int) -> Any:
        device = self.device
        assert device is not None
        if _is(node, "CallExpression") and _is(node.callee, "MemberExpression"):
            name = None if node.callee.computed else node.callee.property.name
            args = node.arguments or []
            # this.capabilities.includes("text.rgb")
            if name == "includes" and len(args) == 1 and _string(args[0]):
                names = _member_names(node.callee.object)
                if names and names[-1] == "capabilities":
                    return _string(args[0]) in device.features
            if name in self.methods and not args:
                result = self.simplify(self.methods[name], depth + 1)
                return result  # bool, or the remaining condition
            return None
        if _is(node, "BinaryExpression"):
            left, right = node.left, node.right
            if node.operator in ("===", "==", "!==", "!="):
                for one, other in ((left, right), (right, left)):
                    wanted = self._literal(one)
                    if wanted is _NO_VALUE:
                        continue
                    names = _member_names(_unwrap(other))
                    if not names:
                        continue
                    actual = {
                        "applicationScreenType": device.screen_type,
                        "model": device.model,
                    }.get(names[-1], _NO_VALUE)
                    if actual is _NO_VALUE:
                        continue
                    equal = actual == wanted
                    return equal if node.operator in ("===", "==") else not equal
            if node.operator in (">", ">=", "<", "<="):
                # $e.infoscreenSize().width > 24
                if (
                    _is(left, "MemberExpression")
                    and not left.computed
                    and left.property.name == "width"
                    and _is(left.object, "CallExpression")
                    and _is(left.object.callee, "MemberExpression")
                    and "screenSize"
                    in str(getattr(left.object.callee.property, "name", ""))
                    and _is(right, "Literal")
                    and isinstance(right.value, (int, float))
                ):
                    width, limit = device.screen_width, right.value
                    return {
                        ">": width > limit,
                        ">=": width >= limit,
                        "<": width < limit,
                        "<=": width <= limit,
                    }[node.operator]
        return None

    def _collect(self, obj: dict[str, Any], prefix: str) -> None:
        for key, value in obj.items():
            path = f"{prefix}.{key}" if prefix else key
            self.values[path] = value
            if isinstance(value, dict):
                self._collect(value, path)

    # names -> settings -----------------------------------------------------

    def resolve(self, names: list[str], *, new: bool = False) -> str | None:
        """The setting a property chain refers to.

        ``new`` also accepts a setting that is not stored yet below a known
        object ("gradient" -> "animated_background.gradient.palete").
        """
        clean = [n for n in names if n not in _STATE_NAMES]
        for i in range(len(clean)):
            candidate = ".".join(clean[i:])
            if candidate in self.values:
                return candidate
        if not clean:
            return None
        last = clean[-1]
        hits = [p for p in self.paths if p == last or p.endswith("." + last)]
        if len(hits) == 1:
            return hits[0]
        if not new:
            return None
        for i in range(len(clean) - 1, 0, -1):
            parent = ".".join(clean[:i])
            parents = [
                p
                for p in self.paths
                if (p == parent or p.endswith("." + parent))
                and isinstance(self.values[p], dict)  # only inside objects
            ]
            if len(parents) == 1:
                return f"{parents[0]}.{'.'.join(clean[i:])}"
        return None

    def translate(self, key: str) -> str | None:
        """English text of a translation key ("settings_effect.speed")."""
        if key not in self._translations:
            self._translations[key] = _lookup(self.js, key.split(".")) or ""
        return self._translations[key] or None

    def label_of(self, node: Any) -> str | None:
        """Text of a label node: "Speed", t("settings_speed"), props?.t(...)."""
        node = _unwrap(node)
        if (text := _string(node)) is not None:
            return text
        if _is(node, "CallExpression") and len(node.arguments) == 1:
            key = _string(node.arguments[0])
            if key and re.fullmatch(r"[\w.]+", key):
                if text := self.translate(key):
                    return text
                if "_" in key or "." in key:  # a translation key without text
                    return _humanize(key.rsplit(".", 1)[-1].removeprefix("settings_"))
        return None


def _option_list(page: _Page, node: Any) -> list[FieldOption] | None:
    """[{title: "None", key: "none"}, ...] -> options.

    Lists generated by the page ([0, 1, 2].map(e => ({title: ..., key: e})))
    are worked out first.
    """
    if node is not None and not _is(node, "ArrayExpression"):
        values = _evaluate(node, {})
        if not isinstance(values, list) or not values:
            return None
        generated = []
        for value in values:
            if not isinstance(value, dict) or "key" not in value:
                return None
            title = value.get("title")
            generated.append(
                FieldOption(
                    label=str(title) if title not in (None, "") else str(value["key"]),
                    value=value["key"],
                )
            )
        return generated
    if not _is(node, "ArrayExpression") or not node.elements:
        return None
    options = []
    for element in node.elements:
        if not _is(element, "ObjectExpression"):
            return None
        key = _prop(element, "key")
        title = _prop(element, "title")
        if not _is(key, "Literal"):
            return None
        label = page.label_of(title) if title is not None else None
        options.append(FieldOption(label=label or str(key.value), value=key.value))
    return options


def _evaluate(node: Any, env: dict[str, Any], depth: int = 0) -> Any:
    """Value of a simple expression, or _NO_VALUE.

    Covers what pages use to generate lists: numbers, strings, arrays,
    + - * / %, "".concat(...), a ? b : c and list.map(function (e, i) {...}).
    In a map, a branch that yields "" (an unlabelled slider step) takes the
    other branch's text, so every step gets a label.
    """
    if node is None or depth > 8:
        return _NO_VALUE
    kind = getattr(node, "type", None)
    if kind == "Literal":
        return node.value
    if kind == "Identifier":
        return env.get(node.name, _NO_VALUE)
    if kind == "TemplateLiteral":
        parts = []
        for i, quasi in enumerate(node.quasis):
            parts.append(quasi.value.cooked)
            if i < len(node.expressions):
                value = _evaluate(node.expressions[i], env, depth + 1)
                if value is _NO_VALUE:
                    return _NO_VALUE
                parts.append(_js_text(value))
        return "".join(parts)
    if kind == "ArrayExpression":
        values = [_evaluate(e, env, depth + 1) for e in node.elements or []]
        return _NO_VALUE if any(v is _NO_VALUE for v in values) else values
    if kind == "UnaryExpression" and node.operator in ("-", "+"):
        value = _evaluate(node.argument, env, depth + 1)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return -value if node.operator == "-" else value
        return _NO_VALUE
    if kind == "BinaryExpression" and node.operator in ("+", "-", "*", "/", "%"):
        left = _evaluate(node.left, env, depth + 1)
        right = _evaluate(node.right, env, depth + 1)
        if left is _NO_VALUE or right is _NO_VALUE:
            return _NO_VALUE
        if node.operator == "+" and (isinstance(left, str) or isinstance(right, str)):
            return _js_text(left) + _js_text(right)
        if not all(isinstance(v, (int, float)) for v in (left, right)):
            return _NO_VALUE
        try:
            result = {
                "+": lambda: left + right,
                "-": lambda: left - right,
                "*": lambda: left * right,
                "/": lambda: left / right,
                "%": lambda: left % right,
            }[node.operator]()
        except ZeroDivisionError:
            return _NO_VALUE
        return (
            int(result) if isinstance(result, float) and result.is_integer() else result
        )
    if kind == "ObjectExpression":
        obj: dict[str, Any] = {}
        for prop in node.properties or []:
            name = _prop_name(prop)
            value = _evaluate(getattr(prop, "value", None), env, depth + 1)
            if name is None or value is _NO_VALUE:
                return _NO_VALUE
            obj[name] = value
        return obj
    if (
        kind == "CallExpression"
        and _is(node.callee, "Identifier")
        and node.callee.name in ("String", "Number")
        and len(node.arguments or []) == 1
    ):
        value = _evaluate(node.arguments[0], env, depth + 1)
        if value is _NO_VALUE:
            return _NO_VALUE
        if node.callee.name == "String":
            return _js_text(value)
        try:
            number = float(value)
        except TypeError, ValueError:
            return _NO_VALUE
        return int(number) if number.is_integer() else number
    if kind == "ConditionalExpression":
        yes = _evaluate(node.consequent, env, depth + 1)
        no = _evaluate(node.alternate, env, depth + 1)
        if env.get("__labels__") and "" in (yes, no):
            return no if yes == "" else yes  # label every step
        test = _evaluate(node.test, env, depth + 1)
        if test is _NO_VALUE:
            return _NO_VALUE
        return yes if test else no
    if kind == "CallExpression" and _is(node.callee, "MemberExpression"):
        name = None if node.callee.computed else node.callee.property.name
        target = _evaluate(node.callee.object, env, depth + 1)
        args = node.arguments or []
        if name == "concat" and isinstance(target, str):
            values = [_evaluate(a, env, depth + 1) for a in args]
            if any(v is _NO_VALUE for v in values):
                return _NO_VALUE
            return target + "".join(_js_text(v) for v in values)
        if (
            name == "map"
            and isinstance(target, list)
            and args
            and _is_function(args[0])
        ):
            function = args[0]
            params = [p.name for p in function.params if _is(p, "Identifier")]
            statements = getattr(function.body, "body", None)
            body = function.body
            if isinstance(statements, list):
                if len(statements) != 1 or not _is(statements[0], "ReturnStatement"):
                    return _NO_VALUE
                body = statements[0].argument
            out = []
            for index, item in enumerate(target):
                local = {**env}
                for param, value in zip(params, (item, index), strict=False):
                    local[param] = value
                value = _evaluate(body, local, depth + 1)
                if value is _NO_VALUE:
                    return _NO_VALUE
                out.append(value)
            return out
    return _NO_VALUE


def _js_text(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _tick_options(node: Any, current: Any) -> list[FieldOption] | None:
    """Slider with named steps (ticksData: ["Left", "Middle", "Right"]).

    Steps may also be generated: [-180, ..., 180].map(e => e + "°").
    """
    if node is None:
        return None
    values = _evaluate(node, {"__labels__": True})
    if not isinstance(values, list) or not values:
        return None
    labels = [v if isinstance(v, str) else None for v in values]
    if any(label is None or label == "" for label in labels):
        return None
    as_text = isinstance(current, str)
    return [
        FieldOption(label=str(label), value=str(i) if as_text else i)
        for i, label in enumerate(labels)
    ]


def _array_variable(page: _Page, name: str, use: int) -> Any:
    """Array assigned to a (minified) variable: the nearest one before a use,
    else the first one after it (``opts: zn`` ... ``zn = [...]``)."""
    before = after = None
    for node in page.nodes:
        if (
            _is(node, "VariableDeclarator")
            and _is(node.id, "Identifier")
            and node.id.name == name
        ):
            value = node.init
        elif (
            _is(node, "AssignmentExpression")
            and _is(node.left, "Identifier")
            and node.left.name == name
        ):
            value = node.right
        else:
            continue
        if not _is(value, "ArrayExpression") and not (
            _is(value, "CallExpression")
            and _is(value.callee, "MemberExpression")
            and isinstance(_evaluate(value, {}), list)
        ):
            continue  # generated lists only when they can be worked out
        start = node.range[0]
        if start < use and (before is None or start > before[0]):
            before = (start, value)
        elif start >= use and (after is None or start < after[0]):
            after = (start, value)
    found = before or after
    return found[1] if found else None


def _section_header(path: tuple[Any, ...]) -> str | None:
    """Header above an element in a list: [..., Header({title: "Pixel"}), X]."""
    for i in range(len(path) - 1, 0, -1):
        if not _is(path[i - 1], "ArrayExpression"):
            continue
        elements = path[i - 1].elements
        if path[i] not in elements:
            return None
        for element in reversed(elements[: elements.index(path[i])]):
            args = element.arguments if _is(element, "CallExpression") else None
            props: Any = args[-1] if args else None
            if _is(props, "ObjectExpression") and len(props.properties) == 1:
                # Header({title: "Pixel"}) or ListHeader({children: "Pixel"})
                for name in ("title", "children"):
                    if (title := _string(_prop(props, name))) is not None:
                        return title
        return None
    return None


@dataclass(slots=True)
class _Found:
    label: str | None = None
    label_rank: int = 9  # 0: {name, field}, 1: {title, valueChanged}, 2: call
    named: list[tuple[int, str]] = field(default_factory=list)  # {name, field}
    header: str | None = None
    options: list[FieldOption] | None = None
    min_colors: int | None = None
    max_colors: int | None = None
    rules: set[str] = field(default_factory=set)
    unknown: bool = False
    sites: list[tuple[Any, ...]] = field(default_factory=list)
    bound: bool = False  # a selection bound through its "value"
    # per place on the page: (never shown here, rules, condition unclear)
    places: list[tuple[bool, set[str], bool]] = field(default_factory=list)


def analyse(
    js: str,
    settings: dict[str, Any],
    device: DeviceFacts | None = None,
    data: dict[str, Any] | None = None,
    *,
    title: str = "",
    layout: dict[str, Any] | None = None,
) -> Analysis:
    """Describe the settings of an app from its settings page (blocking).

    With ``device``, checks of the device's capabilities and screen are
    decided; settings the page never shows on that device are left out.
    ``data`` holds the answers of the app actions and the app files the page
    loads ("action:settings.flags", "resource:/res/assets/x.json"); with it,
    settings the page calculates are worked out by running the page.
    """
    page = _Page(js, settings, device)
    found: dict[str, _Found] = {}

    def entry(key: str) -> _Found:
        return found.setdefault(key, _Found())

    _find_fields(page, entry)
    _find_setter_fields(page, entry)
    _find_handler_fields(page, entry)
    _find_bound_selects(page, entry)
    debug_tab = _debug_range(page)

    def on_debug_tab(site: tuple[Any, ...]) -> bool:
        return (
            debug_tab is not None and debug_tab[0] <= site[-1].range[0] < debug_tab[1]
        )

    def only_on_debug_tab(info: _Found) -> bool:
        return bool(info.sites) and all(on_debug_tab(site) for site in info.sites)

    analysis = Analysis()
    # selections bound through "value": named after their group ("Background")
    for key, info in found.items():
        if info.bound and info.label is None:
            groups = [
                k
                for k in found
                if key.startswith(k + ".") and found[k].label and not found[k].bound
            ]
            info.label = (
                found[max(groups, key=len)].label
                if groups
                else _humanize(key.rsplit(".", 1)[-1])
            )
    keys = [k for k in found if k not in _SKIP_FIELDS and found[k].label]
    _resolve_options(page, keys, found)
    known = page_options(page)
    for key in keys:  # options found anywhere count for "value" conditions
        if found[key].options:
            known.setdefault(key, list(found[key].options or []))
    for key in keys:  # the label on the normal tabs wins over the Debug tab's
        normal = [lbl for pos, lbl in found[key].named if not _inside(pos, debug_tab)]
        if normal:
            found[key].label = normal[0]
    for key in keys:
        info = found[key]
        for site in info.sites:
            _conditions(page, key, site, info)
        shown = [place for place in info.places if not place[0]]
        if info.places and not shown:
            analysis.hidden.append(key)  # never shown on this device
            continue
        # shown wherever one of its places is: only conditions all share
        info.rules = (
            set.intersection(*(place[1] for place in shown)) if shown else set()
        )
        info.unknown = any(place[2] for place in shown)
    keys = [k for k in keys if k not in analysis.hidden]
    analysis.labels = {k: found[k].label or k for k in analysis.hidden}
    # rules only on settings that exist and are not inside another setting's
    # value (a gradient's "style", a mask's "id"); groups of settings are fine
    values = {k: _kind(k, page.values.get(k), found[k]) for k in keys}
    leaves = [k for k in keys if values[k] is not None]
    for key in keys:
        info = found[key]
        info.rules = {
            r
            for r in info.rules
            if r.lstrip("!").startswith("@")  # answers the page asked for
            or (
                (base := r.lstrip("!").split("=")[0]) != key
                and (base in page.values or base.split(".")[0] in page.values)
                and not any(base.startswith(k + ".") for k in leaves)
            )
        }

    # internal flags no page lets you change (has_frame_opts): with device
    # facts known, conditions on them are decided by their current value
    if page.device is not None:
        for key in list(keys):
            info = found[key]
            for rule in sorted(info.rules):
                base = rule.lstrip("!").split("=")[0]
                if base in keys or base not in page.values or base.startswith("@"):
                    continue
                if not _requirement_met(rule, page.settings):
                    analysis.hidden.append(key)
                    analysis.labels[key] = info.label or key
                    keys.remove(key)
                    break
                info.rules.discard(rule)

    fields: list[EffectField] = []
    for key in keys:
        info = found[key]
        kind = _kind(key, page.values.get(key), info)
        if kind is None:
            continue
        debug = only_on_debug_tab(info)
        if debug and kind == KIND_PERCENT:
            kind = KIND_RAW_NUMBER  # debug values: free numbers, no 0-100 range
        label = info.label or key
        if debug and not label.startswith("Debug"):
            label = f"Debug {label}"  # hidden in the LaMetric app
        fields.append(
            EffectField(
                key=key,
                label=label,
                kind=kind,
                options=tuple(info.options or ()),
                min_colors=info.min_colors or 1,
                max_colors=info.max_colors or 10,
                requires=tuple(sorted(info.rules)) or None,
                debug=debug,
            )
        )
        if info.unknown:
            analysis.not_understood.append(key)
    _data_sources(page, keys, found, analysis)
    analysis.presets = _presets(page)
    headers = {k: found[k].header for k in keys}
    analysis.fields = _tidy(fields, page.settings, headers)
    analysis.fields += _debug_ranges(page, keys, found, analysis.fields, debug_tab)
    if _needs_running(found, analysis):
        _add_live_fields(page, analysis, data, title, layout)
    return analysis


def _needs_running(found: dict[str, _Found], analysis: Analysis) -> bool:
    """Settings the page edits that the reading could not describe.

    (Patchwork Quilts: the pattern and its colours, which the page works out
    from the chosen pattern.)
    """
    described = {f.key for f in analysis.fields} | {
        k for f in analysis.fields for k in f.keys
    }
    for key in found:
        if key in described or key in analysis.hidden or key in _SKIP_FIELDS:
            continue
        if any(d.startswith(key + ".") for d in described):
            continue
        return True
    return False


_LIVE_KINDS = {
    "choice": KIND_LIVE_CHOICE,
    "item": KIND_LIVE_ITEM,
    "color": KIND_LIVE_COLOR,
}


def _add_live_fields(
    page: _Page,
    analysis: Analysis,
    data: dict[str, Any] | None,
    title: str,
    layout: dict[str, Any] | None,
) -> None:
    """Run the page and add the settings only running it reveals."""
    device = page.device
    args = PageArgs(
        PageCode(page.js, page.tree),
        dict(data or {}),
        title,
        sorted(device.features) if device else [],
        (device.screen_type or "freeform") if device else "freeform",
        dict(layout or {}),
    )
    known = {f.key for f in analysis.fields} | {
        k for f in analysis.fields for k in f.keys
    }
    try:
        live: list[LiveField] = discover(args, page.settings, known)
    except (LivePageError, JSError, RecursionError) as error:
        analysis.live_error = str(error)[:200]
        return
    if not live:
        analysis.live_error = "running the page showed no further settings"
        return
    keys = {f.key for f in live}
    analysis.fields = [f for f in analysis.fields if f.key not in keys]
    for item in live:
        analysis.fields.append(
            EffectField(
                key=item.key,
                label=item.label,
                kind=_LIVE_KINDS[item.kind],
                locator=item.locator,
            )
        )
    analysis.live = sorted(keys)
    analysis.not_understood = [k for k in analysis.not_understood if k not in keys]


def _inside(position: int, span: tuple[int, int] | None) -> bool:
    return span is not None and span[0] <= position < span[1]


def _debug_ranges(
    page: _Page,
    keys: list[str],
    found: dict[str, _Found],
    fields: list[EffectField],
    debug_tab: tuple[int, int] | None,
) -> list[EffectField]:
    """Debug tab sliders set the range of a setting ("speed_min"/"speed_max").

    Named as on the Debug tab; where two would share a name, by the
    setting's own label ("Debug Pixel speed min").
    """
    labels = {f.key: f.label for f in fields}
    ranged = [
        k
        for k in keys
        if f"{k}_min" in page.values
        and f"{k}_max" in page.values
        and any(_inside(pos, debug_tab) for pos, _ in found[k].named)
    ]
    names = {
        k: next(lbl for pos, lbl in found[k].named if _inside(pos, debug_tab))
        for k in ranged
    }
    counts: dict[str, int] = {}
    for name in names.values():
        counts[name] = counts.get(name, 0) + 1
    extra: list[EffectField] = []
    for key in ranged:
        name = names[key] if counts[names[key]] == 1 else labels.get(key, key)
        extra.extend(
            EffectField(
                key=f"{key}_{end}",
                label=f"Debug {name} {end}",
                kind=KIND_RAW_NUMBER,
                debug=True,
            )
            for end in ("min", "max")
        )
    return extra


def _is_image(value: Any) -> bool:
    return isinstance(value, str) and value.startswith("data:image/")


def _kind(key: str, value: Any, info: _Found) -> str | None:
    if info.options:
        return KIND_CHOICE
    # images kept in the settings: a GIF list or a single icon
    if isinstance(value, list) and (
        (value and all(isinstance(v, dict) and _is_image(v.get("icon")) for v in value))
        or (not value and key.rsplit(".", 1)[-1] == "icons")
    ):
        return KIND_GIF_LIST
    if isinstance(value, dict) and _is_image(value.get("icon")) and "name" in value:
        return KIND_CLOCK_ICON
    # pictures from the app's own files, picked from a list (flags)
    if (
        isinstance(value, list)
        and value
        and all(
            isinstance(v, dict)
            and isinstance(v.get("image"), str)
            and v["image"].startswith(("res/", "/res/"))
            and isinstance(v.get("name"), str)
            for v in value
        )
    ):
        return KIND_FLAG_LIST
    if key.rsplit(".", 1)[-1] == "mask" and isinstance(value, dict):
        return KIND_MASK
    if isinstance(value, bool):
        return KIND_SWITCH
    if isinstance(value, (int, float)) or (
        isinstance(value, str) and _NUMBER.fullmatch(value)
    ):
        return KIND_PERCENT
    if isinstance(value, str) and _HEX.fullmatch(value):
        return KIND_HEX_COLOR
    if isinstance(value, list) and all(
        isinstance(v, str) and _HEX.fullmatch(v) for v in value
    ):
        return KIND_COLOR_LIST
    if (isinstance(value, dict) and isinstance(value.get("values"), list)) or (
        value is None and key.rsplit(".", 1)[-1] in ("palete", "palette")
    ):
        return KIND_GRADIENT
    if value is None and info.min_colors is not None:
        return KIND_COLOR_LIST
    return None


def _find_fields(page: _Page, entry: Any) -> None:
    """Settings the page edits, with label, options and colour counts."""
    for node, live in _walk(page.tree):
        if _is(node, "ObjectExpression"):
            path = tuple(live)
            # {name: "Speed", field: "speed", opts: x, maxColorCount: 5}
            key = _string(_prop(node, "field"))
            label = page.label_of(_prop(node, "name"))
            if key in page.values and label:
                info = entry(key)
                _set_label(info, label, 0)
                info.named.append((node.range[0], label))
                info.header = info.header or _section_header(path)
                info.sites.append(path)
                opts = _prop(node, "opts")
                if _is(opts, "Identifier"):
                    options = _option_list(
                        page, _array_variable(page, opts.name, node.range[0])
                    )
                    info.options = info.options or options
                for attr, name in (
                    ("min_colors", "minColorCount"),
                    ("max_colors", "maxColorCount"),
                ):
                    count = _prop(node, name)
                    if _is(count, "Literal") and isinstance(count.value, (int, float)):
                        setattr(info, attr, int(count.value))
                continue
            # {title: "Speed", value: s, valueChanged: f("speed")}
            title = _prop(node, "title")
            changed = _prop(node, "valueChanged")
            if title is not None and changed is not None:
                key = _field_written_by(page, changed)
                label = page.label_of(title)
                if key and label:
                    info = entry(key)
                    _set_label(info, label, 1)
                    info.header = info.header or _section_header(path)
                    info.sites.append(path)
                    ticks = _prop(node, "ticksData")
                    if _is(ticks, "Identifier"):
                        declared = page.declaration(ticks.name, node.range[0])
                        ticks = declared.init if declared is not None else None
                    info.options = info.options or _tick_options(
                        ticks, page.values.get(key)
                    )
        elif _is(node, "CallExpression"):
            path = tuple(live)
            # helper(t("settings_speed"), "speed", [{title, key}, ...])
            args = node.arguments or []
            for i in range(1, len(args)):
                key = _string(args[i])
                if key not in page.values:
                    continue
                label = page.label_of(args[i - 1])
                if not label:
                    continue
                info = entry(key)
                _set_label(info, label, 2)
                info.sites.append((*path, args[i]))
                if i + 1 < len(args):
                    info.options = info.options or _option_list(page, args[i + 1])


def _set_label(info: _Found, label: str, rank: int) -> None:
    """Keep the label from the most explicit declaration."""
    if rank < info.label_rank:
        info.label, info.label_rank = label, rank


def _field_written_by(page: _Page, node: Any) -> str | None:
    """Setting a valueChanged handler writes: f("speed") or valueChanged("speed", e)."""
    if _is(node, "Identifier"):  # valueChanged: setX (hook-style setter)
        return page.hook_setting(node.name, node.range[0])
    if _is(node, "SequenceExpression"):  # (n = "flag", function (e) {...n...})
        for inner, _ in _walk(node):
            if (
                _is(inner, "AssignmentExpression")
                and (key := _string(inner.right)) in page.values
            ):
                return key
    if _is(node, "CallExpression"):
        for arg in node.arguments or []:
            if (key := _string(arg)) in page.values:
                return key
    if _is_function(node):
        for inner, _ in _walk(node.body):
            if _is(inner, "CallExpression"):
                for arg in inner.arguments or []:
                    if (key := _string(arg)) in page.values:
                        return key
                # hook style: [value, setX] = useSetting("speed"); setX(t)
                if _is(inner.callee, "Identifier"):
                    if key := page.hook_setting(inner.callee.name, inner.range[0]):
                        return key
    return None


def _find_setter_fields(page: _Page, entry: Any) -> None:
    """Methods like setGradientColors(e) { this.state.value.gradient.palete = e }.

    The setting is changed where the method is called; the label comes from
    the element that calls it ({title: ..., valueChanged: () => c.setX(e)}).
    """
    setters: dict[str, str] = {}
    for node in page.nodes:
        if not _is(node, "ObjectExpression"):
            continue
        name = _string(_prop(node, "key"))
        body = _prop(node, "value")
        if not name or not name.startswith(("set", "update")) or not _is_function(body):
            continue
        for inner, _ in _walk(body.body):
            if _is(inner, "AssignmentExpression") and _is(
                inner.left, "MemberExpression"
            ):
                names = _member_names(inner.left)
                if len([n for n in names if n not in _STATE_NAMES]) < 2:
                    continue
                if key := page.resolve(names, new=True):
                    setters[name] = key
    if not setters:
        return
    for node, live in _walk(page.tree):
        if (
            _is(node, "CallExpression")
            and _is(node.callee, "MemberExpression")
            and not node.callee.computed
            and node.callee.property.name in setters
        ):
            path = tuple(live)
            key = setters[node.callee.property.name]
            info = entry(key)
            info.sites.append((*path, node.callee))
            if info.label is None:
                info.label = _label_near(page, path)


def _find_handler_fields(page: _Page, entry: Any) -> None:
    """Component methods that pass a value on as a setting.

    ``{key: "valueChanged", value: function (e) {this.props.valueChanged(
    "clockface", t)}}`` in a component, used there as ``valueChanged:
    this.valueChanged``. Only uses inside the same component count.
    """
    for methods, live in _walk(page.tree):
        if not _is(methods, "ArrayExpression"):
            continue
        writers: dict[str, str] = {}
        for element in methods.elements or []:
            if not _is(element, "ObjectExpression"):
                continue
            name = _string(_prop(element, "key"))
            body = _prop(element, "value")
            if not name or not _is_function(body):
                continue
            for inner, _ in _walk(body.body):
                if (
                    _is(inner, "CallExpression")
                    and _is(inner.callee, "MemberExpression")
                    and not inner.callee.computed
                    and inner.callee.property.name == "valueChanged"
                    and inner.arguments
                    and (key := _string(inner.arguments[0])) in page.values
                ):
                    writers[name] = key
        if not writers:
            continue
        for node, inner_live in _walk(methods):
            # handler passed on: {valueChanged: this.valueChanged}
            if (
                _is(node, "Property")
                and _is(node.value, "MemberExpression")
                and not node.value.computed
                and _is(node.value.object, "ThisExpression")
                and node.value.property.name in writers
                and _prop_name(node) != "key"
            ):
                key = writers[node.value.property.name]
                path = (*live, *inner_live[1:])
                info = entry(key)
                info.sites.append(path)
                if info.label is None:
                    _set_label(info, _label_near(page, path) or _humanize(key), 3)


def _find_bound_selects(page: _Page, entry: Any) -> None:
    """Selections bound to a setting: {opts: x, value: state.value.type, ...}.

    The options are resolved later (option lists of the page).
    """
    for node, live in _walk(page.tree):
        if not _is(node, "ObjectExpression"):
            continue
        opts = _prop(node, "opts")
        value = _unwrap(_prop(node, "value"))
        if opts is None or _prop(node, "valueChanged") is None:
            continue
        if not _is(value, "MemberExpression"):
            continue
        key = page.resolve(_member_names(value))
        if key is None or _prop(node, "field") is not None:
            continue
        info = entry(key)
        info.sites.append(tuple(live))
        info.bound = True


def _option_lists(page: _Page) -> list[tuple[tuple[int, int], list[FieldOption]]]:
    """Option lists of the page with where they are defined.

    ``a = [{title, key}, ...]`` plus ``a.push({title, key})`` in the same
    function; pushes under device checks that fail are left out ("Weather"
    is not offered on the SKY).
    """
    lists: list[tuple[tuple[int, int], list[FieldOption]]] = []
    for node, live in _walk(page.tree):
        if not (
            _is(node, "VariableDeclarator")
            and _is(node.id, "Identifier")
            and _is(node.init, "ArrayExpression")
        ):
            continue
        options = _option_list(page, node.init)
        if not options:
            continue
        scope = next((n for n in reversed(live) if _is_function(n)), None)
        name = node.id.name
        if scope is not None:
            for inner, inner_live in _walk(scope.body):
                if not (
                    _is(inner, "CallExpression")
                    and _is(inner.callee, "MemberExpression")
                    and not inner.callee.computed
                    and inner.callee.property.name == "push"
                    and _is(inner.callee.object, "Identifier")
                    and inner.callee.object.name == name
                    and inner.range[0] > node.range[0]
                    and len(inner.arguments or []) == 1
                ):
                    continue
                pushed = _option_list(
                    page, _Node("ArrayExpression", elements=[inner.arguments[0]])
                )
                if not pushed:
                    continue
                # "sa5" != model && a.push(...): only where the check passes
                parent: Any = inner_live[-2] if len(inner_live) > 1 else None
                if (
                    _is(parent, "LogicalExpression")
                    and parent.operator == "&&"
                    and parent.right is inner
                    and page.simplify(parent.left) is False
                ):
                    continue
                options = options + pushed
        span = scope.range if scope is not None else node.range
        lists.append(((span[0], span[1]), options))
    return lists


def _resolve_options(page: _Page, keys: list[str], found: dict[str, _Found]) -> None:
    """Options for settings with a text value but no options yet.

    The option list must hold the setting's current value; lists inside the
    component the setting opens (or its group's) are preferred.
    """
    lists = _option_lists(page)
    if not lists:
        return
    for key in keys:
        info = found[key]
        value = page.values.get(key)
        if info.options or not isinstance(value, str) or _NUMBER.fullmatch(value):
            continue  # only text values; numbers are sliders, not options
        matching = [
            (span, options)
            for span, options in lists
            if any(str(o.value) == str(value) for o in options)
        ]
        distinct = {
            tuple((o.label, o.value) for o in opts): opts for _, opts in matching
        }
        if len(distinct) == 1:
            info.options = next(iter(distinct.values()))
            continue
        # several candidates: the one closest to where the setting is shown
        if matching and info.sites:
            at = info.sites[0][-1].range[0]
            matching.sort(key=lambda item: abs(item[0][0] - at))
            info.options = matching[0][1]


_LOADERS = ("triggerCommand", "triggerAction", "invokeAction")


def _source_of(node: Any) -> str | None:
    """ "action:x" for triggerCommand("x"), "resource:y" for urlForResource("y")."""
    for inner, _ in _walk(node):
        if not (_is(inner, "CallExpression") and _is(inner.callee, "MemberExpression")):
            continue
        name = None if inner.callee.computed else inner.callee.property.name
        arg = _string((inner.arguments or [None])[0])
        if arg and name in _LOADERS:
            return f"action:{arg}"
        if arg and name == "urlForResource":
            return f"resource:{arg}"
    return None


def state_sources(page: _Page) -> tuple[set[str], set[str], dict[str, str]]:
    """App actions and files the page loads, and the state each one fills.

    ``.then(() => H.triggerCommand("settings.flags")).then(e =>
    r.setState({flags: ...}))``: state "flags" comes from the action.
    Cached on the page.
    """
    cached = getattr(page, "_sources", None)
    if cached is not None:
        return cached  # type: ignore[no-any-return]
    actions: set[str] = set()
    resources: set[str] = set()
    state_from: dict[str, str] = {}
    for node in page.nodes:
        if not (_is(node, "CallExpression") and _is(node.callee, "MemberExpression")):
            continue
        name = None if node.callee.computed else node.callee.property.name
        arg = _string((node.arguments or [None])[0])
        if name in _LOADERS and arg:
            actions.add(arg)
        elif name == "urlForResource" and arg:
            resources.add(arg)
        if name != "then" or not node.arguments or not _is_function(node.arguments[0]):
            continue
        # where the data of this step comes from: the call it follows
        previous = node.callee.object
        source = None
        if _is(previous, "CallExpression") and _is(previous.callee, "MemberExpression"):
            if not previous.callee.computed and previous.callee.property.name == "then":
                source = (
                    _source_of(previous.arguments[0]) if previous.arguments else None
                )
            else:
                source = _source_of(previous)
        if source is None:
            continue
        for inner, _ in _walk(node.arguments[0].body):
            if (
                _is(inner, "CallExpression")
                and _is(inner.callee, "MemberExpression")
                and not inner.callee.computed
                and inner.callee.property.name == "setState"
                and inner.arguments
                and _is(inner.arguments[0], "ObjectExpression")
            ):
                for prop in inner.arguments[0].properties or []:
                    if (state := _prop_name(prop)) is not None:
                        state_from[state] = source
    result = (actions, resources, state_from)
    page._sources = result  # type: ignore[attr-defined]
    return result


def _data_sources(
    page: _Page, keys: list[str], found: dict[str, _Found], analysis: Analysis
) -> None:
    """Data the page loads, and which settings' choices come from it.

    ``{options: r.state.flags, valueChanged: ... "flag" ...}``: the flag
    choices come from the action that fills ``state.flags``.
    """
    actions, resources, state_from = state_sources(page)
    analysis.actions = sorted(actions)
    analysis.resources = sorted(resources)
    for key in keys:
        for site in found[key].sites:
            element = next(
                (n for n in reversed(site) if _is(n, "ObjectExpression")), None
            )
            options = (
                _unwrap(_prop(element, "options")) if element is not None else None
            )
            names = _member_names(options) if _is(options, "MemberExpression") else []
            if names and names[-1] in state_from:
                analysis.options_from[key] = state_from[names[-1]]


def _presets(page: _Page) -> list[dict[str, Any]]:
    """Named gradients written into the page (JSON.parse('{"presets": [...]}'))

    The largest list of entries with a name and colour stops wins.
    """
    best: list[dict[str, Any]] = []
    for node in page.nodes:
        if not (
            _is(node, "CallExpression")
            and _is(node.callee, "MemberExpression")
            and not node.callee.computed
            and node.callee.property.name == "parse"
            and node.arguments
            and _string(node.arguments[0])
        ):
            continue
        try:
            data = json.loads(_string(node.arguments[0]) or "")
        except ValueError:
            continue
        # {"presets": [...]}, {"u": [...]} or a bare list
        candidates = list(data.values()) if isinstance(data, dict) else [data]
        for presets in candidates:
            if not isinstance(presets, list):
                continue
            valid = [
                p
                for p in presets
                if isinstance(p, dict)
                and isinstance(p.get("name"), str)
                and isinstance(p.get("values"), list)
                and all(isinstance(v, dict) and "color" in v for v in p["values"])
            ]
            if len(valid) > len(best):
                best = valid
    return best


def _label_near(page: _Page, path: tuple[Any, ...]) -> str | None:
    """Title or name of the closest element around a call."""
    for node in reversed(path):
        if _is(node, "ObjectExpression"):
            for name in ("title", "name"):
                if (label := page.label_of(_prop(node, name))) is not None:
                    return label
    return None


def _debug_range(page: _Page) -> tuple[int, int] | None:
    """Where the hidden Debug tab's content is defined (parser positions).

    The page adds ``{name: "Debug", content: X({})}`` (or ``r.DebugTab()``)
    to its tabs; X is a component (function) defined in the page.
    """
    component = use = None
    method = False
    for node in page.nodes:
        if _is(node, "ObjectExpression") and _string(_prop(node, "name")) == "Debug":
            content = _prop(node, "content")
            if not _is(content, "CallExpression"):
                continue
            args = content.arguments or []
            if args and _is(args[0], "Identifier"):
                component, use, method = args[0].name, node.range[0], False
            elif (
                _is(content.callee, "MemberExpression") and not content.callee.computed
            ):
                component, use, method = (
                    content.callee.property.name,
                    node.range[0],
                    True,
                )
    if component is None or use is None:
        return None
    best = None
    for node in page.nodes:
        body = None
        if method:
            # r.DebugTab = function (e) {...}
            if (
                _is(node, "AssignmentExpression")
                and _is(node.left, "MemberExpression")
                and not node.left.computed
                and node.left.property.name == component
                and _is_function(node.right)
            ):
                body = node.right
        elif (
            _is(node, "VariableDeclarator")
            and _is(node.id, "Identifier")
            and node.id.name == component
            and _is_function(node.init)
        ):
            body = node.init
        elif (
            _is(node, "FunctionDeclaration")
            and _is(node.id, "Identifier")
            and node.id.name == component
        ):
            body = node
        if body is None:
            continue
        # minified names repeat: the definition closest to the Debug tab
        if best is None or abs(body.range[0] - use) < abs(best.range[0] - use):
            best = body
    return (best.range[0], best.range[1]) if best is not None else None


# Dependencies ------------------------------------------------------------------


def _binding(page: _Page, name: str, scope: Any) -> str | None:
    """Setting held by a local variable: {value: c, valueChanged: f("move")}."""
    if scope is None:
        return None
    for node, _ in _walk(scope):
        if _is(node, "ObjectExpression"):
            value = _prop(node, "value")
            if _is(value, "Identifier") and value.name == name:
                for prop in node.properties or []:
                    if key := _field_written_by(page, getattr(prop, "value", None)):
                        return key
        elif (
            _is(node, "VariableDeclarator")
            and _is(node.id, "Identifier")
            and node.id.name == name
            and node.init is not None
        ):
            member = _unwrap(node.init)
            if _is(member, "MemberExpression"):
                return page.resolve(_member_names(member))
    return None


def _select_with_option(page: _Page, value: Any, found_options: Any) -> str | None:
    hits = [
        key
        for key, options in found_options.items()
        if any(o.value == value for o in options)
    ]
    return hits[0] if len(hits) == 1 else None


def _rule(page: _Page, node: Any, positive: bool, scope: Any) -> list[str] | None:
    """Condition -> rules ("key", "!key", "key=value"), None if not understood."""
    if not positive and len(_split(node, "||")) > 1:
        # "A || B || show(x)": x needs A and B off
        rules = [_rule(page, d, False, scope) for d in _split(node, "||")]
        return None if any(r is None for r in rules) else [x for r in rules for x in r]  # type: ignore[union-attr]
    parts = [p for p in _split(node, "&&") if not _is_null_check(p)]
    if len(parts) != 1:
        if not positive or not parts:
            return None
        rules = [_rule(page, p, True, scope) for p in parts]
        return None if any(r is None for r in rules) else [x for r in rules for x in r]  # type: ignore[union-attr]
    part = _unwrap(parts[0])
    if _is(part, "UnaryExpression") and part.operator == "!":
        return _rule(page, part.argument, not positive, scope)
    if _is(part, "Identifier"):
        key = _binding(page, part.name, scope)
        return [key if positive else f"!{key}"] if key else None
    if _is(part, "MemberExpression"):
        if part.computed or part.property.name in _SIZE_PROPS:
            return None
        # state.alignmentVisibility.verticalOffset: an answer the page asked for
        names = _full_names(node, part)
        state_from = state_sources(page)[2]
        for i, name in enumerate(names):
            if name in state_from and (i == 0 or names[i - 1] == "state"):
                rule = f"@{state_from[name]}|{'.'.join(names[i + 1 :])}"
                return [rule if positive else f"!{rule}"]
        key = page.resolve(_member_names(part))
        return [key if positive else f"!{key}"] if key else None
    if _is(part, "BinaryExpression") and part.operator in ("===", "==") and positive:
        literal, other = (
            (part.left, part.right)
            if _is(part.left, "Literal")
            else (part.right, part.left)
        )
        if not _is(literal, "Literal") or literal.value is None:
            return None
        member = _unwrap(other)
        if not _is(member, "MemberExpression"):
            return None
        names = _member_names(member)
        if names and names[-1] in _SIZE_PROPS:
            return None
        key = page.resolve(names)
        if key is None and names and names[-1] == "value":
            # sub-page's own value: the dropdown that has this option
            key = _select_with_option(page, literal.value, page_options(page))
        return [f"{key}={literal.value}"] if key else None
    return None


def _full_names(test: Any, member: Any) -> list[str]:
    """Property chain of a member through the test's temporary variables.

    ``null === (o = i.state) || ... || null === (a = o.alignmentVisibility)
    ? void 0 : a.verticalOffset`` -> state, alignmentVisibility, verticalOffset.
    """
    assigned: dict[str, Any] = {}
    for node, _ in _walk(test):
        if (
            _is(node, "AssignmentExpression")
            and node.operator == "="
            and _is(node.left, "Identifier")
        ):
            assigned.setdefault(node.left.name, node.right)
    names: list[str] = []
    current = member
    for _ in range(12):
        while _is(current, "MemberExpression") and not current.computed:
            names.insert(0, current.property.name)
            current = current.object
        if _is(current, "Identifier") and current.name in assigned:
            current = assigned.pop(current.name)
            continue
        break
    return names


def page_options(page: _Page) -> dict[str, list[FieldOption]]:
    """Dropdown options found on the page (cached on the page)."""
    cached: dict[str, list[FieldOption]] | None = getattr(page, "_options", None)
    if cached is None:
        cached = {}
        for node in page.nodes:
            if _is(node, "CallExpression"):
                args = node.arguments or []
                for i in range(len(args) - 1):
                    key = _string(args[i])
                    if key in page.values and (opts := _option_list(page, args[i + 1])):
                        cached[key] = opts
        page._options = cached  # type: ignore[attr-defined]
    return cached


def _conditions(page: _Page, key: str, site: tuple[Any, ...], info: _Found) -> None:
    """Collect the conditions around one place where a setting is shown."""
    scope = next((n for n in reversed(site) if _is_function(n)), None)
    rules: set[str] = set()
    never = unclear = False

    def apply(test: Any, positive: bool) -> None:
        nonlocal never, unclear
        decided = page.simplify(test)
        if isinstance(decided, bool):
            if decided is not positive:
                never = True  # this branch is never shown on this device
            return
        found = _rule(page, decided, positive, scope)
        if found is None:
            unclear = True
        else:
            rules.update(found)
            if any(f"!{r}" in rules for r in rules if not r.startswith("!")):
                never = True  # contradicting conditions: never shown

    # {..., valueChanged: f("reverse"), disabled: !c}: usable while not disabled
    for node in reversed(site[-4:]):
        if _is(node, "ObjectExpression"):
            disabled = _prop(node, "disabled")
            if disabled is not None:
                apply(disabled, False)
            break
    for i in range(len(site) - 1, 0, -1):
        child, up = site[i], site[i - 1]
        test, positive = None, True
        if _is(up, "LogicalExpression") and up.right is child:
            if up.operator == "&&":
                test = up.left
            elif up.operator == "||":
                test, positive = up.left, False
        elif _is(up, "ConditionalExpression") and up.test is not child:
            test, positive = up.test, up.consequent is child
        elif _is(up, "IfStatement") and up.test is not child:
            test, positive = up.test, up.consequent is child
        if test is None or all(_is_null_check(p) for p in _split(test, "&&")):
            continue
        apply(test, positive)
    info.places.append((never, rules, unclear))


def _tidy(
    fields: list[EffectField],
    settings: dict[str, Any],
    headers: dict[str, str | None],
) -> list[EffectField]:
    """Unique labels ("Pixel speed"); hue/saturation/value as one colour."""
    counts: dict[str, int] = {}
    for f in fields:
        counts[f.label] = counts.get(f.label, 0) + 1
    tidy = []
    for f in fields:
        if counts[f.label] > 1:
            if header := headers.get(f.key):
                label = f"{header} {f.label.lower()}"
            else:
                label = f"{f.label} ({_humanize(f.key.rsplit('.', 1)[-1]).lower()})"
            f = EffectField(**{**_as_dict(f), "label": label})
        tidy.append(f)
    if {"color_h", "color_s", "color_v"} <= set(settings):
        tidy = [f for f in tidy if f.key not in ("color_h", "color_s", "color_v")]
        tidy.insert(
            0,
            EffectField(
                key="color_hsv",
                label="Color",
                kind=KIND_HSV_COLOR,
                keys=("color_h", "color_s", "color_v"),
            ),
        )
    return tidy


def _as_dict(f: EffectField) -> dict[str, Any]:
    return {name: getattr(f, name) for name in EffectField.__dataclass_fields__}


# Storage -------------------------------------------------------------------------


def to_json(analysis: Analysis) -> dict[str, Any]:
    """Store an analysis (Home Assistant storage)."""
    return {
        "fields": [
            {
                "key": f.key,
                "label": f.label,
                "kind": f.kind,
                "options": [{"label": o.label, "value": o.value} for o in f.options],
                "min_colors": f.min_colors,
                "max_colors": f.max_colors,
                "keys": list(f.keys),
                "requires": list(f.requires_all),
                "debug": f.debug,
                "locator": list(f.locator),
            }
            for f in analysis.fields
        ],
        "not_understood": analysis.not_understood,
        "hidden": analysis.hidden,
        "hidden_labels": analysis.labels,
        "actions": analysis.actions,
        "resources": analysis.resources,
        "options_from": analysis.options_from,
        "presets": analysis.presets,
        "live": analysis.live,
        "live_error": analysis.live_error,
    }


def from_json(data: dict[str, Any]) -> Analysis:
    """Load a stored analysis."""
    return Analysis(
        fields=[
            EffectField(
                key=f["key"],
                label=f["label"],
                kind=f["kind"],
                options=tuple(
                    FieldOption(label=o["label"], value=o["value"])
                    for o in f.get("options") or []
                ),
                min_colors=int(f.get("min_colors", 1)),
                max_colors=int(f.get("max_colors", 10)),
                keys=tuple(f.get("keys") or ()),
                requires=tuple(f.get("requires") or ()) or None,
                debug=bool(f.get("debug")),
                locator=tuple(f.get("locator") or ()),
            )
            for f in data.get("fields") or []
        ],
        not_understood=list(data.get("not_understood") or []),
        hidden=list(data.get("hidden") or []),
        labels=dict(data.get("hidden_labels") or {}),
        actions=list(data.get("actions") or []),
        resources=list(data.get("resources") or []),
        options_from=dict(data.get("options_from") or {}),
        presets=list(data.get("presets") or []),
        live=list(data.get("live") or []),
        live_error=data.get("live_error"),
    )
