"""Run an app's settings page the way the LaMetric app shows it.

The page's React components are rendered with the interpreter in
``js_runtime``: elements are recorded, hooks keep their state here, the
page's SDK object answers with the widget's settings and the data the page
loads (app actions, app files). The result is what the LaMetric app would
show for the current settings: which settings are visible, which choices
they offer, and what the page writes when one is changed (including the
corrections the page makes on its own, such as resetting a colour scheme a
new pattern does not offer).

Used where the static analysis cannot work out a setting because the page
calculates it (Patchwork Quilts).
"""

from __future__ import annotations

import copy
import math
import re
from dataclasses import dataclass, field
from typing import Any

from .js_runtime import (
    HOLE,
    UNDEFINED,
    Element,
    Interpreter,
    JSArray,
    JSError,
    JSFunction,
    JSObject,
    Native,
    PageCode,
    Promise,
    Scope,
    Stub,
    js_str,
    strict_equals,
    to_js,
    to_python,
)

RESOURCE_PREFIX = "res-url:"
_HEX = re.compile(r"#[0-9a-fA-F]{6}")
_MAX_PASSES = 8
_FRAGMENT = "Fragment"


@dataclass(slots=True)
class Rendered:
    """One rendered element (of the page or of a library component)."""

    element: Element
    path: str
    page: tuple[str, ...]
    children: list[Rendered] = field(default_factory=list)
    route: bool = False

    @property
    def is_page_component(self) -> bool:
        return isinstance(self.element.type, JSFunction)


@dataclass(slots=True)
class Input:
    """A setting control the page shows ({title, value, valueChanged})."""

    page: tuple[str, ...]  # titles of the sub-pages leading to it
    title: str
    occurrence: int  # among controls with the same title on that page
    props: Any
    rendered: Rendered
    container: bool = False  # edits an object/list on a page of its own

    @property
    def locator(self) -> tuple[str, ...]:
        return (*self.page, self.title, str(self.occurrence))

    @property
    def value(self) -> Any:
        return self.props.get("value", UNDEFINED)

    @property
    def options(self) -> list[Any] | None:
        options = self.props.get("options")
        return list(options) if isinstance(options, list) else None

    @property
    def ticks(self) -> list[Any] | None:
        ticks = self.props.get("ticksData")
        return list(ticks) if isinstance(ticks, list) else None


class LivePageError(Exception):
    """The page could not be run (unsupported code or no root component)."""


class LivePage:
    """One run of a settings page for one widget's settings."""

    def __init__(
        self,
        code: PageCode,
        settings: dict[str, Any],
        data: dict[str, Any] | None = None,
        *,
        title: str = "",
        features: list[str] | None = None,
        screen_type: str = "freeform",
        layout: dict[str, Any] | None = None,
        budget: int | None = None,
    ) -> None:
        self.code = code
        self.original = copy.deepcopy(settings)
        self.data = data or {}
        self.rt = Interpreter(code, budget=budget)
        self.settings = to_js(copy.deepcopy(settings))
        self.saved: Any = None
        self.title = title
        self.features = features or []
        self.screen_type = screen_type
        self.layout = layout or {}
        self.dirty = False
        self.errors: list[str] = []
        self._hooks: dict[str, list[Any]] = {}
        self._hook_path = ""
        self._hook_index = 0
        self._effects: list[tuple[Any, Any]] = []
        self._instances: dict[str, JSObject] = {}
        self._pushed: list[Any] = []
        self.pages: list[tuple[tuple[str, ...], Any, str]] = []  # opened sub-pages
        self.navigator = self._make_navigator()
        self.rt.stub_member = self._stub_member
        self.rt.stub_call = self._stub_call
        self.rt.on_construct = self._on_construct
        self.rt.component_base = self._component_base()
        self.root_component = self._find_root()
        self.root: JSObject = self.rt.construct(
            self.root_component, [JSObject(navigator=self.navigator, key="Home")]
        )
        if not isinstance(self.root, JSObject):
            raise LivePageError("The page's main component could not be created")
        self.tree: list[Rendered] = []
        self.render()

    # React stand-ins -------------------------------------------------------------

    def _component_base(self) -> Native:
        def set_state(this: Any, args: list[Any]) -> Any:
            partial = args[0] if args else UNDEFINED
            state = this.get("state")
            if not isinstance(state, dict):
                state = JSObject()
                this["state"] = state
            if isinstance(partial, (JSFunction, Native)):
                partial = self.rt.call(partial, this, [state, this.get("props")])
            if isinstance(partial, dict):
                state.update(partial)
                self.dirty = True
            if len(args) > 1 and isinstance(args[1], (JSFunction, Native)):
                self.rt.call(args[1], this, [])
            return UNDEFINED

        def construct(args: list[Any]) -> Any:
            return JSObject(props=args[0] if args else UNDEFINED)

        base = Native(lambda this, args: UNDEFINED, "Component", construct)
        base.props["prototype"] = JSObject(
            setState=Native(set_state, "setState"),
            forceUpdate=Native(lambda this, args: UNDEFINED, "forceUpdate"),
            isReactComponent=JSObject(),
        )
        return base

    def _stub_member(self, stub: Stub, name: str) -> Any:
        if name in ("jsx", "jsxs", "jsxDEV"):
            return Native(
                lambda this, args: Element(
                    args[0] if args else UNDEFINED,
                    args[1] if len(args) > 1 else JSObject(),
                    args[2] if len(args) > 2 else None,
                ),
                name,
            )
        if name == "createElement":
            return Native(self._create_element, name)
        if name == "Fragment":
            return _FRAGMENT
        if name in ("Component", "PureComponent"):
            return self.rt.component_base
        if name in ("useState", "useReducer"):
            return Native(self._use_state, name)
        if name in ("useEffect", "useLayoutEffect"):
            return Native(self._use_effect, name)
        if name == "useRef":
            return Native(self._use_ref, name)
        if name == "useMemo":
            return Native(lambda this, args: self.rt.call(args[0], UNDEFINED, []), name)
        if name == "useCallback":
            return Native(lambda this, args: args[0] if args else UNDEFINED, name)
        if name == "useContext":
            return Native(lambda this, args: UNDEFINED, name)
        return Stub((*stub.path, name))

    def _stub_call(self, stub: Stub, this: Any, args: list[Any]) -> Any:
        # axios: get(urlForResource("/res/assets/x.json")) -> the app file
        for arg in args:
            if isinstance(arg, str) and arg.startswith(RESOURCE_PREFIX):
                path = arg[len(RESOURCE_PREFIX) :]
                key = f"resource:{path}"
                if key in self.data:
                    return Promise(JSObject(data=to_js(copy.deepcopy(self.data[key]))))
                return Promise(error=JSError(f"no data for {path}"))
        return Stub((*stub.path, "()"))

    def _create_element(self, this: Any, args: list[Any]) -> Any:
        props = (
            JSObject(args[1])
            if len(args) > 1 and isinstance(args[1], dict)
            else JSObject()
        )
        children = args[2:]
        if children:
            props["children"] = children[0] if len(children) == 1 else JSArray(children)
        return Element(args[0] if args else UNDEFINED, props, props.get("key"))

    def _slots(self) -> list[Any]:
        slots = self._hooks.setdefault(self._hook_path, [])
        return slots

    def _use_state(self, this: Any, args: list[Any]) -> Any:
        slots = self._slots()
        index = self._hook_index
        self._hook_index += 1
        if index >= len(slots):
            initial = args[0] if args else UNDEFINED
            if isinstance(initial, (JSFunction, Native)):
                initial = self.rt.call(initial, UNDEFINED, [])
            slots.append([initial])
        cell = slots[index]

        def setter(_this: Any, values: list[Any]) -> Any:
            value = values[0] if values else UNDEFINED
            if isinstance(value, (JSFunction, Native)):
                value = self.rt.call(value, UNDEFINED, [cell[0]])
            if not strict_equals(value, cell[0]):
                cell[0] = value
                self.dirty = True
            return UNDEFINED

        return JSArray([cell[0], Native(setter, "setState")])

    def _use_effect(self, this: Any, args: list[Any]) -> Any:
        slots = self._slots()
        index = self._hook_index
        self._hook_index += 1
        deps = args[1] if len(args) > 1 else UNDEFINED
        if index >= len(slots):
            slots.append([None])
            changed = True
        else:
            previous = slots[index][0]
            changed = (
                not isinstance(deps, list)
                or not isinstance(previous, list)
                or len(deps) != len(previous)
                or any(
                    not strict_equals(a, b)
                    for a, b in zip(deps, previous, strict=False)
                )
            )
        if changed:
            slots[index][0] = JSArray(deps) if isinstance(deps, list) else deps
            self._effects.append(args[0] if args else UNDEFINED)
        return UNDEFINED

    def _use_ref(self, this: Any, args: list[Any]) -> Any:
        slots = self._slots()
        index = self._hook_index
        self._hook_index += 1
        if index >= len(slots):
            slots.append(JSObject(current=args[0] if args else UNDEFINED))
        return slots[index]

    def _make_navigator(self) -> JSObject:
        def push(this: Any, args: list[Any]) -> Any:
            self._pushed.append(args[0] if args else UNDEFINED)
            return Promise()

        nothing = Native(lambda this, args: Promise())
        return JSObject(
            pushPage=Native(push, "pushPage"),
            popPage=nothing,
            replacePage=nothing,
            resetPage=nothing,
            bringPageTop=nothing,
        )

    # the page's SDK ------------------------------------------------------------------

    def _on_construct(self, fn: Any, instance: Any) -> Any:
        """Point the page's SDK object at this run instead of the SKY."""
        if not isinstance(instance, JSObject) or self.rt.get(
            instance, "saveCurrentAppSettings"
        ) in (UNDEFINED, None):
            return instance

        def save(this: Any, args: list[Any]) -> Any:
            self.saved = to_python(args[0]) if args else None
            return Promise(UNDEFINED)

        def action(this: Any, args: list[Any]) -> Any:
            name = js_str(args[0]) if args else ""
            key = f"action:{name}"
            if key in self.data:
                return Promise(to_js(copy.deepcopy(self.data[key])))
            return Promise(error=JSError(f"no answer for {name}"))

        def resource_url(this: Any, args: list[Any]) -> Any:
            return RESOURCE_PREFIX + (js_str(args[0]) if args else "")

        failing = Native(lambda this, args: Promise(error=JSError("not available")))
        instance.update(
            init=Native(lambda this, args: Promise(UNDEFINED), "init"),
            currentAppSettings=self.settings,
            manifest=JSObject(title=self.title),
            currentAppPackage="",
            currentAppInstance="",
            locale="en_US",
            capabilities=JSArray(self.features),
            applicationScreenType=self.screen_type,
            displayLayout=to_js(self.layout),
            saveCurrentAppSettings=Native(save, "saveCurrentAppSettings"),
            triggerCommand=Native(action, "triggerCommand"),
            triggerAction=Native(action, "triggerAction"),
            invokeAction=Native(action, "invokeAction"),
            urlForResource=Native(resource_url, "urlForResource"),
            fetchProperty=failing,
            widgetProxy=failing,
        )
        return instance

    def _find_root(self) -> Any:
        """The page's main component (Onsen navigator's initialRoute)."""
        stack = [self.code.tree]
        while stack:
            node = stack.pop()
            if (
                node.type == "Property"
                and not node.computed
                and getattr(node.key, "name", None) == "initialRoute"
                and node.value.type == "ObjectExpression"
            ):
                for prop in node.value.properties:
                    if (
                        getattr(prop.key, "name", None) == "component"
                        and prop.value.type == "Identifier"
                    ):
                        scope = self.rt.lazy_scope(self.code.function_of(prop))
                        component = self.rt.lookup(scope, prop.value.name)
                        if isinstance(component, JSFunction):
                            return component
            stack.extend(_kids(node))
        raise LivePageError("No main component found")

    # rendering ---------------------------------------------------------------

    def render(self) -> None:
        """Render the main page and the opened sub-pages until nothing changes."""
        for _ in range(_MAX_PASSES):
            self.dirty = False
            self._effects = []
            tree = self._render_root()
            effects, self._effects = self._effects, []
            for effect in effects:
                self._safe_call(effect, UNDEFINED, [])
            self.tree = tree
            if not self.dirty:
                return

    def _render_root(self) -> list[Rendered]:
        tree: list[Rendered] = []
        render = self.rt.get(self.root, "render")
        element = self._safe_call(render, self.root, [])
        tree += self._expand(element, "root", ())
        for page, route, path in list(self.pages):
            for node in self._expand(self._route_element(route), path, page):
                node.route = True  # the page itself, not a control on it
                tree.append(node)
        return tree

    def _route_element(self, route: Any) -> Element:
        component = (
            self.rt.get(route, "component") if isinstance(route, dict) else UNDEFINED
        )
        props = self.rt.get(route, "props") if isinstance(route, dict) else UNDEFINED
        props = JSObject(props) if isinstance(props, dict) else JSObject()
        props.setdefault("navigator", self.navigator)
        return Element(component, props)

    def _safe_call(self, fn: Any, this: Any, args: list[Any]) -> Any:
        try:
            return self.rt.call(fn, this, args)
        except (JSError, RecursionError) as error:
            trail = " <- ".join(getattr(error, "trail", None) or [])
            self.errors.append(
                f"{str(error)[:200]} [{trail}]" if trail else str(error)[:200]
            )
            return UNDEFINED

    def _expand(self, node: Any, path: str, page: tuple[str, ...]) -> list[Rendered]:
        if isinstance(node, list):
            out: list[Rendered] = []
            for i, item in enumerate(node):
                out += self._expand(item, f"{path}.{i}", page)
            return out
        if not isinstance(node, Element):
            return []
        kind = node.type
        key = node.key if node.key not in (None, UNDEFINED) else ""
        here = f"{path}/{_type_name(kind)}{key}"
        rendered = Rendered(node, here, page)
        if isinstance(kind, JSFunction):
            if self._is_class(kind):
                instance = self._instances.get(here)
                if instance is None:
                    instance = self.rt.construct(kind, [node.props])
                    self._instances[here] = instance
                instance["props"] = node.props
                output = self._safe_call(self.rt.get(instance, "render"), instance, [])
            else:
                saved = (self._hook_path, self._hook_index)
                self._hook_path, self._hook_index = here, 0
                try:
                    output = self._safe_call(kind, UNDEFINED, [node.props])
                finally:
                    self._hook_path, self._hook_index = saved
            rendered.children = self._expand(output, here, page)
            # tabs: content handed over in props but not shown right now
            shown = {id(r.element) for r in _walk_rendered(rendered.children)}
            for name, value in list(node.props.items()):
                if name == "children" or not _holds_elements(value):
                    continue
                hidden = [e for e in _elements_in(value) if id(e) not in shown]
                rendered.children += self._expand(hidden, f"{here}.{name}", page)
            return [rendered]
        # library component or HTML element: its children and element props
        children: list[Rendered] = []
        for name, value in list(node.props.items()):
            if name == "children" or _holds_elements(value):
                children += self._expand(_elements_in(value), f"{here}.{name}", page)
        source, row = node.props.get("dataSource"), node.props.get("renderRow")
        if isinstance(source, list) and isinstance(row, (JSFunction, Native)):
            for i, item in enumerate(list(source)):
                if item is HOLE:
                    continue  # lists skip the gaps of sparse arrays
                output = self._safe_call(row, UNDEFINED, [item, i])
                children += self._expand(output, f"{here}.row{i}", page)
        rendered.children = children
        return [rendered]

    def _is_class(self, fn: JSFunction) -> bool:
        prototype = fn.props.get("prototype")
        return isinstance(prototype, JSObject) and self.rt.get(
            prototype, "render"
        ) not in (
            UNDEFINED,
            None,
        )

    # controls ----------------------------------------------------------------

    def inputs(self) -> list[Input]:
        """The setting controls currently shown, sub-pages included."""
        found: list[Input] = []
        counts: dict[tuple[tuple[str, ...], str], int] = {}

        def visit(nodes: list[Rendered]) -> None:
            for node in nodes:
                props = node.element.props
                changed = props.get("valueChanged")
                if (
                    node.is_page_component
                    and not node.route
                    and isinstance(changed, (JSFunction, Native))
                ):
                    title = _title_of(props) or _shown_text(node.children)
                    slot = (node.page, title)
                    counts[slot] = counts.get(slot, 0) + 1
                    value = props.get("value", UNDEFINED)
                    container = isinstance(value, (dict, list)) or (
                        value in (UNDEFINED, None)
                        and bool(_clickables(node.children))
                        and not _is_leaf_props(props)
                    )
                    found.append(
                        Input(
                            node.page, title, counts[slot] - 1, props, node, container
                        )
                    )
                    if container:
                        continue
                visit(node.children)

        visit(self.tree)
        return found

    def find(self, locator: tuple[str, ...]) -> Input | None:
        """The control at a locator (opening the sub-pages on the way)."""
        *page, title, occurrence = locator
        if tuple(page) and not self.open_path(tuple(page)):
            return None
        return next(
            (
                i
                for i in self.inputs()
                if i.page == tuple(page)
                and i.title == title
                and str(i.occurrence) == occurrence
            ),
            None,
        )

    def open(self, container: Input) -> bool:
        """Open the sub-page a control leads to (as tapping it would)."""
        page = (*container.page, container.title)
        if any(p == page for p, _, _ in self.pages):
            return True
        for clickable in _clickables(container.rendered.children):
            self._pushed = []
            self._safe_call(clickable, UNDEFINED, [Stub(("event",))])
            if self._pushed:
                route = self._pushed[-1]
                self.pages.append((page, route, f"page:{'/'.join(page)}"))
                self.render()
                return True
        return False

    def open_path(self, page: tuple[str, ...]) -> bool:
        for depth in range(1, len(page) + 1):
            wanted = page[:depth]
            if any(p == wanted for p, _, _ in self.pages):
                continue
            container = next(
                (
                    i
                    for i in self.inputs()
                    if i.container and (*i.page, i.title) == wanted
                ),
                None,
            )
            if container is None or not self.open(container):
                return False
        return True

    def change(self, control: Input, value: Any) -> dict[str, Any]:
        """Change a control as the user would; returns the settings written."""
        self.saved = None
        self._safe_call(control.props.get("valueChanged"), UNDEFINED, [to_js(value)])
        self.render()
        return self.written()

    def choose(self, container: Input, item: Any) -> dict[str, Any]:
        """Pick an item on a container's sub-page (pattern list and similar)."""
        if not self.open(container):
            return {}
        page = (*container.page, container.title)
        pressed = None
        for node in self.tree:
            if node.page != page:
                continue
            pressed = _clickable_with(node, item)
            if pressed is not None:
                break
        if pressed is None:
            return {}
        self.saved = None
        self._safe_call(pressed, UNDEFINED, [Stub(("event",))])
        self.render()
        return self.written()

    def written(self) -> dict[str, Any]:
        """Changes the page saved, as dotted paths ("color.scheme")."""
        if self.saved is None:
            return {}
        return settings_diff(self.original, self.saved)


# helpers ----------------------------------------------------------------------------


def _kids(node: Any) -> Any:
    from .js_runtime import _kids as kids

    return kids(node)


def _type_name(kind: Any) -> str:
    if isinstance(kind, JSFunction):
        return f"C{kind.node.range[0]}"
    if isinstance(kind, Stub):
        return kind.path[-1]
    if isinstance(kind, str):
        return kind
    return "?"


def _holds_elements(value: Any, depth: int = 0) -> bool:
    if isinstance(value, Element):
        return True
    if depth > 3:
        return False
    if isinstance(value, list):
        return any(_holds_elements(v, depth + 1) for v in value)
    if isinstance(value, dict):
        return any(_holds_elements(v, depth + 1) for v in value.values())
    return False


def _elements_in(value: Any, depth: int = 0) -> list[Any]:
    if isinstance(value, Element):
        return [value]
    if depth > 3:
        return []
    if isinstance(value, list):
        return [e for v in value for e in _elements_in(v, depth + 1)]
    if isinstance(value, dict):
        return [e for v in value.values() for e in _elements_in(v, depth + 1)]
    return []


def _title_of(props: Any) -> str:
    for name in ("title", "name", "label"):
        value = props.get(name)
        if isinstance(value, str) and value:
            return value
    field_name = props.get("field")
    return field_name if isinstance(field_name, str) else ""


def _walk_rendered(nodes: list[Rendered]) -> Any:
    for node in nodes:
        yield node
        yield from _walk_rendered(node.children)


def _shown_text(nodes: list[Rendered]) -> str:
    """First text a control shows ("Colors" on a list item)."""
    for node in _walk_rendered(nodes):
        text = node.element.props.get("children")
        if isinstance(text, str) and text.strip():
            return text.strip()
    return ""


def _is_leaf_props(props: Any) -> bool:
    return any(isinstance(props.get(n), list) for n in ("ticksData", "opts"))


def _clickables(nodes: list[Rendered]) -> list[Any]:
    """onClick handlers below, not inside other controls."""
    found: list[Any] = []
    for node in nodes:
        props = node.element.props
        if node.is_page_component and isinstance(
            props.get("valueChanged"), (JSFunction, Native)
        ):
            continue
        click = props.get("onClick")
        if isinstance(click, (JSFunction, Native)):
            found.append(click)
        found += _clickables(node.children)
    return found


def _clickable_with(node: Rendered, item: Any) -> Any:
    """The onClick handler whose function holds ``item`` (a list entry)."""
    click = node.element.props.get("onClick")
    if isinstance(click, JSFunction) and _closure_holds(click.scope, item):
        return click
    for child in node.children:
        found = _clickable_with(child, item)
        if found is not None:
            return found
    return None


def _closure_holds(scope: Scope | None, item: Any, depth: int = 0) -> bool:
    while scope is not None and depth < 3:
        if any(v is item for v in scope.vars.values()):
            return True
        scope = scope.parent
        depth += 1
    return False


def settings_diff(old: Any, new: Any, prefix: str = "") -> dict[str, Any]:
    """Changed settings as dotted paths; objects that lost keys as a whole."""
    if isinstance(old, dict) and isinstance(new, dict) and set(old) <= set(new):
        changes: dict[str, Any] = {}
        for key, value in new.items():
            path = f"{prefix}.{key}" if prefix else key
            if key not in old:
                changes[path] = value
            elif old[key] != value:
                changes.update(settings_diff(old[key], value, path))
        return changes
    if old == new:
        return {}
    return {prefix: new} if prefix else (new if isinstance(new, dict) else {})


def is_hex(value: Any) -> bool:
    return isinstance(value, str) and bool(_HEX.fullmatch(value))


# Finding the settings behind the controls --------------------------------------


@dataclass(slots=True)
class LiveField:
    """A setting found by running the page."""

    key: str  # settings path the control writes ("color.scheme")
    kind: str  # "choice", "item" or "color"
    label: str
    locator: tuple[str, ...]


@dataclass(slots=True)
class PageArgs:
    """Everything a page run needs besides the settings."""

    code: PageCode
    data: dict[str, Any] = field(default_factory=dict)
    title: str = ""
    features: list[str] = field(default_factory=list)
    screen_type: str = "freeform"
    layout: dict[str, Any] = field(default_factory=dict)

    def run(self, settings: dict[str, Any]) -> LivePage:
        return LivePage(
            self.code,
            settings,
            self.data,
            title=self.title,
            features=self.features,
            screen_type=self.screen_type,
            layout=self.layout,
        )


def item_label(item: Any) -> str:
    """Name of a list entry as offered ("3x3 Colors 5 102")."""
    if isinstance(item, dict):
        for name in ("title", "name", "label"):
            value = item.get(name)
            if isinstance(value, str) and value:
                return re.sub(r"\.(png|svg|gif|jpe?g|json)$", "", value).replace(
                    "_", " "
                )
    return js_str(item)


def _js_hue(color: str) -> int | None:
    """Hue of "#rrggbb" in whole degrees, rounded as the page's JavaScript."""
    try:
        value = int(color.lstrip("#"), 16)
    except ValueError:
        return None
    r, g, b = (
        ((value >> 16) & 255) / 255,
        ((value >> 8) & 255) / 255,
        (value & 255) / 255,
    )
    high, low = max(r, g, b), min(r, g, b)
    spread = high - low
    if spread == 0:
        hue = 0.0
    elif high == r:
        hue = math.fmod((g - b) / spread, 6)  # JavaScript % keeps the sign
    elif high == g:
        hue = (b - r) / spread + 2
    else:
        hue = (r - g) / spread + 4
    degrees = math.floor(60 * hue + 0.5)  # Math.round
    return degrees + 360 if degrees < 0 else degrees


def hue_count(item: Any) -> int | None:
    """How many hues a list entry's colours have (the page's grouping of the
    Patchwork Quilts patterns); None for entries without colours."""
    colors = item.get("colors") if isinstance(item, dict) else None
    if not isinstance(colors, list) or not colors:
        return None
    hues = {_js_hue(str(c)) for c in colors}
    return None if None in hues else len(hues)


def choices_of(control: Input) -> list[tuple[str, Any]]:
    """(label, value) of what a choice control offers right now."""
    ticks = control.ticks
    if ticks is not None:
        return [(js_str(t), i) for i, t in enumerate(ticks)]
    out: list[tuple[str, Any]] = []
    for option in control.options or []:
        if isinstance(option, dict):
            key = option.get("key", option.get("value", UNDEFINED))
            label = option.get("title", option.get("label", key))
            out.append((js_str(label), to_python(key)))
        else:
            out.append((js_str(option), to_python(option)))
    return out


def _is_item_list(control: Input) -> bool:
    options = control.options
    return bool(options) and all(isinstance(o, dict) for o in options or [])


def _probe_value(control: Input) -> Any:
    current = to_python(control.value)
    choices = choices_of(control)
    if choices:
        for _, value in choices:
            if value != current and str(value) != str(current):
                return value
        return None
    if is_hex(current):
        return "#010203" if current.lower() != "#010203" else "#030201"
    return None  # switches and numbers are read by the static analysis


def _written_key(changes: dict[str, Any], probe: Any) -> str | None:
    for key, value in changes.items():
        if value == probe or (
            not isinstance(value, (dict, list)) and str(value) == str(probe)
        ):
            return key
    for key, value in changes.items():  # one entry of a list (colour slots)
        if isinstance(value, list) and probe in value:
            return key
    return None


def _item_key(merged: dict[str, Any], changes: dict[str, Any], item: Any) -> str | None:
    """The setting that now holds the chosen entry (not the corrections)."""
    wanted = to_python(item)
    if not isinstance(wanted, dict):
        return None
    for base in dict.fromkeys(k.split(".")[0] for k in changes):
        value = merged.get(base)
        if isinstance(value, dict) and all(
            value.get(k) == v for k, v in wanted.items()
        ):
            return base
    return None


def _merge(settings: dict[str, Any], changes: dict[str, Any]) -> dict[str, Any]:
    merged = copy.deepcopy(settings)
    for key, value in changes.items():
        *parents, leaf = key.split(".") if key else [""]
        target = merged
        for part in parents:
            if not isinstance(target.get(part), dict):
                target[part] = {}
            target = target[part]
        if leaf:
            target[leaf] = copy.deepcopy(value)
    return merged


def _open_all(page: LivePage, depth: int = 3) -> None:
    for _ in range(depth):
        closed = [
            c
            for c in page.inputs()
            if c.container
            and not any(p == (*c.page, c.title) for p, _, _ in page.pages)
        ]
        if not closed:
            return
        for container in closed:
            page.open(container)


def discover(
    args: PageArgs, settings: dict[str, Any], known: set[str]
) -> list[LiveField]:
    """Settings the static analysis could not work out, found by running the page.

    The page is tried in a few states (other entries of loaded lists, other
    choices) so controls that only show up then are found too (the colour
    slots of "My Colors").
    """
    found: dict[tuple[str, ...], LiveField] = {}
    states = [settings]
    explored_items = False
    index = 0
    while index < len(states) and index < 16:
        state = states[index]
        index += 1
        page = args.run(state)
        _open_all(page)
        for control in page.inputs():
            if control.locator in found:
                continue
            if control.container:
                if not _is_item_list(control):
                    continue
                items = list(control.options or [])
                current = to_python(control.value)
                tries = [i for i in _sample(items) if to_python(i) != current]
                if explored_items:
                    tries = tries[:1]  # the key is known; no more states
                for item in tries:
                    probe_page = args.run(state)
                    target = probe_page.find(control.locator)
                    if target is None:
                        continue
                    position = next(i for i, o in enumerate(items) if o is item)
                    own = (target.options or [])[position : position + 1]
                    if not own:
                        continue
                    changes = probe_page.choose(target, own[0])
                    if not changes:
                        continue
                    key = _item_key(_merge(state, changes), changes, own[0])
                    if key is None:
                        continue
                    found.setdefault(
                        control.locator,
                        LiveField(key, "item", control.title, control.locator),
                    )
                    if not explored_items:
                        states.append(_merge(state, changes))
                explored_items = True
                continue
            probe = _probe_value(control)
            if probe is None:
                continue
            probe_page = args.run(state)
            target = probe_page.find(control.locator)
            if target is None:
                continue
            changes = probe_page.change(target, probe)
            key = _written_key(changes, probe)
            if key is None or key in known:
                continue
            kind = "choice" if choices_of(control) else "color"
            found[control.locator] = LiveField(
                key, kind, control.title, control.locator
            )
            if kind == "choice":  # other choices may show other controls
                for _, value in choices_of(control):
                    other = args.run(state)
                    target = other.find(control.locator)
                    if target is not None:
                        result = other.change(target, value)
                        if result:
                            states.append(_merge(state, result))
    return list(found.values())


def _sample(items: list[Any]) -> list[Any]:
    """A few entries that differ the most (first, last, smallest, largest)."""
    if len(items) <= 4:
        return items
    sized = sorted(items, key=lambda i: len(js_str(to_python(i))))
    picks = [items[0], items[-1], sized[0], sized[-1]]
    unique: list[Any] = []
    for pick in picks:
        if not any(p is pick for p in unique):
            unique.append(pick)
    return unique


# Reading and changing live settings -------------------------------------------------


@dataclass(slots=True)
class ControlState:
    """What a live control shows right now."""

    value: Any
    choices: list[tuple[str, Any]]
    items: list[str] = field(default_factory=list)  # entries of a loaded list
    # per entry: the group the page lists it under (Patchwork Quilts: how many
    # hues the pattern has, "2-Colored"); empty when the page does not group
    groups: list[int] = field(default_factory=list)


def snapshot(
    args: PageArgs, settings: dict[str, Any], locators: list[tuple[str, ...]]
) -> dict[tuple[str, ...], ControlState]:
    """State of the live controls for the current settings (missing = hidden)."""
    page = args.run(settings)
    states: dict[tuple[str, ...], ControlState] = {}
    for locator in locators:
        control = page.find(locator)
        if control is None:
            continue
        if control.container:
            options = list(control.options or [])
            counted = [hue_count(o) for o in options]
            groups = [c for c in counted if c is not None]
            if len(groups) == len(options):  # as the page lists them: by
                # group, in their order within it
                order = sorted(range(len(options)), key=lambda i: groups[i])
                options = [options[i] for i in order]
                groups = [groups[i] for i in order]
            else:
                groups = []
            states[locator] = ControlState(
                item_label(control.value) if isinstance(control.value, dict) else None,
                [],
                [item_label(o) for o in options],
                groups,
            )
        else:
            states[locator] = ControlState(
                to_python(control.value), choices_of(control)
            )
    return states


def perform(
    args: PageArgs, settings: dict[str, Any], locator: tuple[str, ...], value: Any
) -> dict[str, Any]:
    """Change a live control; returns the settings the page writes.

    ``value`` is a choice's label, a list entry's label or a colour.
    """
    page = args.run(settings)
    control = page.find(locator)
    if control is None:
        raise LivePageError("This setting is not shown for the current settings")
    if control.container:
        item = next((o for o in control.options or [] if item_label(o) == value), None)
        if item is None:
            raise LivePageError(f"Unknown entry {value}")
        return page.choose(control, item)
    choices = choices_of(control)
    if choices:
        match = next((v for label, v in choices if label == value), None)
        if match is None:
            raise LivePageError(f"{value} is not offered right now")
        return page.change(control, match)
    return page.change(control, value)
