"""A small JavaScript interpreter for running an app's settings page.

Some settings pages calculate what they show from other settings: Patchwork
Quilts offers colour schemes and colour slots depending on the hues of the
chosen pattern, and corrects settings that no longer fit. Instead of copying
that logic by hand, the integration runs the page's own code here.

Only the page's own functions are interpreted. Library modules (React, the
Onsen UI components, axios) are stand-ins: elements are recorded instead of
drawn, hooks keep their state in Python, and the page's SDK object talks to
the integration instead of the SKY. Names are looked up in the page lazily,
so only the code that is needed runs.

Pure Python (the page is parsed with esprima); nothing is executed outside
this interpreter.
"""

from __future__ import annotations

import json
import math
import re
import threading
from collections.abc import Callable, Iterator
from typing import Any

import esprima

# Values -------------------------------------------------------------------------


class _Undefined:
    __slots__ = ()

    def __bool__(self) -> bool:
        return False

    def __repr__(self) -> str:
        return "undefined"


UNDEFINED: Any = _Undefined()


class _Hole(_Undefined):
    """A gap in a sparse array (reads as undefined, skipped by map/forEach)."""

    __slots__ = ()


HOLE: Any = _Hole()


class JSError(Exception):
    """A JavaScript exception (``throw``) or an unsupported construct."""

    def __init__(self, value: Any) -> None:
        super().__init__(value if isinstance(value, str) else js_str(value))
        self.value = value
        self.trail: list[str] = []  # names being worked out when it happened


class JSObject(dict[str, Any]):
    """A plain object; ``proto`` is its prototype."""

    __slots__ = ("proto",)

    def __init__(self, *args: Any, proto: Any = None, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.proto = proto

    __hash__ = object.__hash__  # type: ignore[assignment]

    def __eq__(self, other: object) -> bool:
        return self is other


class JSArray(list[Any]):
    """An array (writes past the end extend it)."""

    __hash__ = object.__hash__  # type: ignore[assignment]

    def __eq__(self, other: object) -> bool:
        return self is other


class Native:
    """A function implemented in Python: ``fn(this, args)``."""

    __slots__ = ("construct", "fn", "name", "props")

    def __init__(
        self,
        fn: Callable[[Any, list[Any]], Any],
        name: str = "",
        construct: Callable[[list[Any]], Any] | None = None,
    ) -> None:
        self.fn = fn
        self.name = name
        self.construct = construct
        self.props: JSObject = JSObject()


class JSFunction:
    """A function of the page with its closure."""

    __slots__ = ("node", "props", "scope", "this")

    def __init__(self, node: Any, scope: Scope, this: Any = None) -> None:
        self.node = node
        self.scope = scope
        self.this = this  # arrow functions keep the surrounding ``this``
        self.props: JSObject = JSObject()


class Stub:
    """Stand-in for library code (React, Onsen UI, axios, the browser)."""

    __slots__ = ("path",)

    def __init__(self, path: tuple[str, ...]) -> None:
        self.path = path

    def __repr__(self) -> str:
        return "<" + ".".join(self.path) + ">"


class Element:
    """A React element: ``jsx(type, props)``."""

    __slots__ = ("key", "props", "type")

    def __init__(self, type_: Any, props: Any, key: Any = None) -> None:
        self.type = type_
        self.props = props if isinstance(props, dict) else JSObject()
        self.key = key


class JSSet:
    """``new Set()`` (objects by identity)."""

    def __init__(self, items: Any = None) -> None:
        self.items: list[Any] = []
        for item in iterate(items) if items not in (None, UNDEFINED) else []:
            self.add(item)

    def add(self, value: Any) -> None:
        if not any(strict_equals(value, v) for v in self.items):
            self.items.append(value)


class JSMap:
    """``new Map()``."""

    def __init__(self) -> None:
        self.items: list[list[Any]] = []

    def find(self, key: Any) -> list[Any] | None:
        return next((p for p in self.items if strict_equals(p[0], key)), None)


class Promise:
    """A promise that settles at once (the page's requests are answered here)."""

    def __init__(self, value: Any = UNDEFINED, error: Any = None) -> None:
        self.value = value
        self.error = error  # JSError or None


# Conversions ----------------------------------------------------------------


def _number(value: float) -> Any:
    """Integral results as int (so "Color " + (1 + 1) is "Color 2")."""
    if isinstance(value, float) and value.is_integer() and abs(value) < 2**53:
        return int(value)
    return value


def to_number(value: Any) -> Any:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return value
    if value is None:
        return 0
    if value is UNDEFINED:
        return math.nan
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return 0
        try:
            if re.fullmatch(r"[+-]?0[xX][0-9a-fA-F]+", text):
                return int(text, 16)
            return _number(float(text))
        except ValueError:
            return math.nan
    if isinstance(value, list):
        return to_number(js_str(value))
    return math.nan


def js_str(value: Any) -> str:
    if value is UNDEFINED:
        return "undefined"
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if math.isnan(value):
            return "NaN"
        if math.isinf(value):
            return "Infinity" if value > 0 else "-Infinity"
        if value.is_integer() and abs(value) < 1e21:
            return str(int(value))
        return repr(value)
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return ",".join("" if v in (None, UNDEFINED) else js_str(v) for v in value)
    if isinstance(value, (JSFunction, Native)):
        return "function"
    if isinstance(value, Stub):
        return ""
    return "[object Object]"


def truthy(value: Any) -> bool:
    if value is UNDEFINED or value is None:
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0 and not (isinstance(value, float) and math.isnan(value))
    if isinstance(value, str):
        return value != ""
    return True


def type_of(value: Any) -> str:
    if value is UNDEFINED:
        return "undefined"
    if value is None:
        return "object"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, (JSFunction, Native, Stub)):
        return "function"
    return "object"


def _is_object(value: Any) -> bool:
    return not isinstance(value, (bool, int, float, str, _Undefined)) and (
        value is not None
    )


def strict_equals(a: Any, b: Any) -> bool:
    if _is_object(a) or _is_object(b):
        return a is b
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    return type(a) is type(b) and a == b


def loose_equals(a: Any, b: Any) -> bool:
    if a in (None, UNDEFINED) or b in (None, UNDEFINED):
        return a in (None, UNDEFINED) and b in (None, UNDEFINED)
    if _is_object(a) and _is_object(b):
        return a is b
    if _is_object(a):
        a = js_str(a)
    if _is_object(b):
        b = js_str(b)
    if isinstance(a, str) and isinstance(b, str):
        return a == b
    return bool(to_number(a) == to_number(b))


def _int32(value: Any) -> int:
    number = to_number(value)
    if not isinstance(number, (int, float)) or math.isnan(number) or math.isinf(number):
        return 0
    number = int(number) & 0xFFFFFFFF
    return number - 0x100000000 if number & 0x80000000 else number


def iterate(value: Any) -> Iterator[Any]:
    if isinstance(value, list):
        return iter([UNDEFINED if v is HOLE else v for v in value])
    if isinstance(value, str):
        return iter(list(value))
    if isinstance(value, JSSet):
        return iter(list(value.items))
    if isinstance(value, JSMap):
        return iter([JSArray(p) for p in value.items])
    if isinstance(value, dict):
        return iter([])
    raise JSError(f"{js_str(value)} is not iterable")


def to_js(value: Any) -> Any:
    """Python data (settings, JSON) as page values."""
    if isinstance(value, dict) and not isinstance(value, JSObject):
        return JSObject({str(k): to_js(v) for k, v in value.items()})
    if isinstance(value, list) and not isinstance(value, JSArray):
        return JSArray(to_js(v) for v in value)
    return value


def to_python(value: Any) -> Any:
    """Page values as JSON-like Python data (undefined members dropped)."""
    if isinstance(value, dict):
        return {
            k: to_python(v)
            for k, v in value.items()
            if v is not UNDEFINED and not isinstance(v, (JSFunction, Native, Stub))
        }
    if isinstance(value, list):
        return [None if v is UNDEFINED or v is HOLE else to_python(v) for v in value]
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


# Control flow ---------------------------------------------------------------


class _Return(Exception):  # noqa: N818
    def __init__(self, value: Any) -> None:
        self.value = value


class _Break(Exception):  # noqa: N818
    def __init__(self, label: str | None) -> None:
        self.label = label


class _Continue(Exception):  # noqa: N818
    def __init__(self, label: str | None) -> None:
        self.label = label


class TooMuchWorkError(JSError):
    """The step budget ran out (endless loop or far too much code)."""


# Static structure of the page -------------------------------------------------

_FUNCTIONS = ("FunctionDeclaration", "FunctionExpression", "ArrowFunctionExpression")


def _kids(node: Any) -> Iterator[Any]:
    for key, value in vars(node).items():
        if key in ("type", "range", "loc"):
            continue
        if isinstance(value, esprima.nodes.Node):
            yield value
        elif isinstance(value, list):
            yield from (v for v in value if isinstance(v, esprima.nodes.Node))


# Babel helpers recognised by their error texts and replaced by Python versions
_HELPERS = {
    "Cannot call a class as a function": "class_call_check",
    "Super expression must either be null or a function": "inherits",
    "Derived constructors may only return object or undefined": "create_super",
    "this hasn't been initialised - super() hasn't been called": "assert_this",
    "Invalid attempt to spread non-iterable instance": "to_array",
    "Invalid attempt to destructure non-iterable instance": "sliced_to_array",
    "getOwnPropertyDescriptors": "object_spread",
}


class PageCode:
    """A parsed page with what the interpreter needs to know about it."""

    def __init__(self, js: str, tree: Any = None) -> None:
        self.js = js
        self.tree = tree or esprima.parseScript(js, {"range": True})
        self.parent: dict[int, Any] = {}
        stack = [self.tree]
        while stack:
            node = stack.pop()
            for kid in _kids(node):
                self.parent[id(kid)] = node
                stack.append(kid)
        self._declared: dict[int, dict[str, list[Any]]] = {}
        self._helpers: dict[int, str | None] = {}
        self._setups: dict[int, dict[str, list[Any]]] = {}
        astral = any(ord(c) > 0xFFFF for c in js)
        self._utf16 = js.encode("utf-16-le", "surrogatepass") if astral else None

    def source(self, node: Any) -> str:
        """Source text of a node (esprima counts UTF-16 units)."""
        start, end = node.range[0], node.range[1]
        if self._utf16 is None:
            return str(self.js[start:end])
        return self._utf16[2 * start : 2 * end].decode("utf-16-le", "replace")

    def function_of(self, node: Any) -> Any:
        """The function (or the program) a node belongs to."""
        current = self.parent.get(id(node))
        while current is not None and current.type not in _FUNCTIONS:
            current = self.parent.get(id(current))
        return current if current is not None else self.tree

    def helper(self, node: Any) -> str | None:
        """Name of a Babel helper this function is, if it is one."""
        if id(node) not in self._helpers:
            found = None
            if node.range[1] - node.range[0] < 1500:
                text = self.source(node)
                found = next((h for t, h in _HELPERS.items() if t in text), None)
                # webpack's module loader: library modules become stand-ins
                if found is None and "exports:{}" in text and ".exports" in text:
                    found = "webpack_require"
            self._helpers[id(node)] = found
        return self._helpers[id(node)]

    def setup_of(self, function: Any, name: str) -> list[Any]:
        """Assignments to members of ``name`` in a function's own statements.

        ``Sdk.prototype.init = function () {...}`` written next to
        ``function Sdk() {}``: run when ``Sdk`` is first used.
        """
        key = id(function)
        if key not in self._setups:
            setups: dict[str, list[Any]] = {}
            body = function.body if function.type in _FUNCTIONS else function
            statements = getattr(body, "body", None)
            for statement in statements if isinstance(statements, list) else []:
                if statement.type != "ExpressionStatement":
                    continue
                expression = statement.expression
                parts = (
                    expression.expressions
                    if expression.type == "SequenceExpression"
                    else [expression]
                )
                for part in parts:
                    if part.type != "AssignmentExpression":
                        continue
                    target = part.left
                    while target.type == "MemberExpression":
                        target = target.object
                    if (
                        target.type == "Identifier"
                        and part.left.type == "MemberExpression"
                    ):
                        setups.setdefault(target.name, []).append(part)
            self._setups[key] = setups
        return self._setups[key].get(name, [])

    def declared(self, function: Any) -> dict[str, list[Any]]:
        """Names declared in a function: params, var, function declarations.

        Each name maps to its declarations in order: ``("param", i)``,
        ``("var", declarator)``, ``("function", node)``, ``("assign", expr)``.
        """
        key = id(function)
        if key in self._declared:
            return self._declared[key]
        names: dict[str, list[Any]] = {}
        if function.type in _FUNCTIONS:
            for i, param in enumerate(function.params or []):
                for name in _pattern_names(param):
                    names.setdefault(name, []).append(("param", i))
            body = function.body
        else:
            body = function
        stack = [body]
        while stack:
            node = stack.pop()
            kind = node.type
            if kind == "FunctionDeclaration":
                if node.id is not None:
                    names.setdefault(node.id.name, []).append(("function", node))
                continue
            if kind in ("FunctionExpression", "ArrowFunctionExpression"):
                continue
            if kind == "VariableDeclarator":
                for name in _pattern_names(node.id):
                    names.setdefault(name, []).append(("var", node))
            elif kind == "CatchClause" and node.param is not None:
                for name in _pattern_names(node.param):
                    names.setdefault(name, []).append(("catch", node))
            elif (
                kind == "AssignmentExpression"
                and node.operator == "="
                and node.left.type == "Identifier"
            ):
                names.setdefault(node.left.name, []).append(("assign", node))
            stack.extend(_kids(node))
        # keep the order of appearance
        for entries in names.values():
            entries.sort(
                key=lambda e: e[1].range[0] if not isinstance(e[1], int) else -1
            )
        self._declared[key] = names
        return names


def _pattern_names(node: Any) -> list[str]:
    if node is None:
        return []
    if node.type == "Identifier":
        return [node.name]
    if node.type == "AssignmentPattern":
        return _pattern_names(node.left)
    if node.type == "RestElement":
        return _pattern_names(node.argument)
    if node.type == "ArrayPattern":
        return [n for e in node.elements or [] for n in _pattern_names(e)]
    if node.type == "ObjectPattern":
        names = []
        for prop in node.properties or []:
            names += _pattern_names(getattr(prop, "value", None) or prop)
        return names
    return []


# Scopes -----------------------------------------------------------------------


class Scope:
    """Variables of one running function (or of a function never run)."""

    __slots__ = ("function", "lazy", "parent", "pending", "this", "vars")

    def __init__(
        self, parent: Scope | None, function: Any = None, *, lazy: bool = False
    ) -> None:
        self.parent = parent
        self.function = function
        self.vars: dict[str, Any] = {}
        # a function the page runs before us (module code): its variables are
        # worked out when first used
        self.lazy = lazy
        self.pending: set[str] = set()
        self.this: Any = UNDEFINED


# The interpreter -----------------------------------------------------------------


class Interpreter:
    """Runs page code. ``sdk_hook`` adjusts the page's SDK object."""

    MAX_STEPS = 3_000_000

    def __init__(self, code: PageCode, *, budget: int | None = None) -> None:
        self.code = code
        self.steps = 0
        self.budget = budget or self.MAX_STEPS
        self._lazy_scopes: dict[int, Scope] = {}
        self.globals = Scope(None, code.tree, lazy=True)
        self._lazy_scopes[id(code.tree)] = self.globals
        self.builtins = _builtins(self)
        # hooks for the page runtime (see live_page)
        self.stub_member: Callable[[Stub, str], Any] | None = None
        self.stub_call: Callable[[Stub, Any, list[Any]], Any] | None = None
        self.on_construct: Callable[[Any, Any], Any] | None = None
        self.component_base: Any = None

    # scopes ---------------------------------------------------------------------

    def lazy_scope(self, function: Any) -> Scope:
        """The scope of a function the page ran before (module code)."""
        key = id(function)
        if key not in self._lazy_scopes:
            parent = self.lazy_scope(self.code.function_of(function))
            self._lazy_scopes[key] = Scope(parent, function, lazy=True)
        return self._lazy_scopes[key]

    def lookup(self, scope: Scope | None, name: str) -> Any:
        while scope is not None:
            if name in scope.vars:
                return scope.vars[name]
            if scope.lazy and (value := self._lazy_value(scope, name)) is not _MISSING:
                return value
            scope = scope.parent
        if name in self.builtins:
            return self.builtins[name]
        if name == "undefined":
            return UNDEFINED
        return Stub(("global", name))

    def _lazy_value(self, scope: Scope, name: str) -> Any:
        entries = self.code.declared(scope.function).get(name)
        if not entries:
            return _MISSING
        if name in scope.pending:
            return UNDEFINED  # used while being worked out
        scope.pending.add(name)
        try:
            value: Any = UNDEFINED
            kinds = {kind for kind, _ in entries}
            if "function" in kinds:
                node = next(n for kind, n in entries if kind == "function")
                value = self.make_function(node, scope)
            elif "param" in kinds:
                value = Stub(("param", name))  # webpack's require and friends
            else:
                for kind, node in entries:
                    if kind == "var" and node.init is not None:
                        value = self.evaluate(node.init, scope)
                        break
                    if kind == "assign":
                        value = self.evaluate(node.right, scope)
                        break
            scope.vars[name] = value
            # module code that sets the object up: X.prototype.y = ..., X.z = ...
            for statement in self.code.setup_of(scope.function, name):
                self.evaluate(statement, scope)
            return value
        except JSError as error:
            error.trail = [*error.trail, name]
            raise
        finally:
            scope.pending.discard(name)

    def assign_name(self, scope: Scope, name: str, value: Any) -> None:
        current: Scope | None = scope
        while current is not None:
            if name in current.vars or (
                current.lazy and name in self.code.declared(current.function)
            ):
                current.vars[name] = value
                return
            current = current.parent
        self.globals.vars[name] = value

    # functions -----------------------------------------------------------------

    def make_function(self, node: Any, scope: Scope) -> Any:
        helper = self.code.helper(node)
        if helper is not None:
            return _HELPER_NATIVES[helper](self)
        this = self._this(scope) if node.type == "ArrowFunctionExpression" else None
        return JSFunction(node, scope, this)

    def _this(self, scope: Scope | None) -> Any:
        while scope is not None:
            if scope.function is not None and scope.function.type in (
                "FunctionExpression",
                "FunctionDeclaration",
            ):
                return scope.this
            scope = scope.parent
        return UNDEFINED

    def call(self, fn: Any, this: Any, args: list[Any]) -> Any:
        self._tick()
        _CTX.rt = self
        if isinstance(fn, Native):
            return fn.fn(this, args)
        if isinstance(fn, JSFunction):
            return self._call_page_function(fn, this, args)
        if isinstance(fn, Stub):
            if self.stub_call is not None:
                return self.stub_call(fn, this, args)
            return Stub((*fn.path, "()"))
        raise JSError(f"{js_str(fn)} is not a function")

    def _call_page_function(self, fn: JSFunction, this: Any, args: list[Any]) -> Any:
        node = fn.node
        scope = Scope(fn.scope, node)
        scope.this = fn.this if node.type == "ArrowFunctionExpression" else this
        if node.type == "FunctionExpression" and node.id is not None:
            scope.vars[node.id.name] = fn
        for name, entries in self.code.declared(node).items():
            if any(kind == "function" for kind, _ in entries):
                decl = next(n for kind, n in entries if kind == "function")
                scope.vars[name] = self.make_function(decl, scope)
            else:
                scope.vars.setdefault(name, UNDEFINED)
        scope.vars["arguments"] = JSArray(args)
        for i, param in enumerate(node.params or []):
            if param.type == "RestElement":
                self._bind(param.argument, JSArray(args[i:]), scope)
            else:
                self._bind(param, args[i] if i < len(args) else UNDEFINED, scope)
        if node.body.type != "BlockStatement":
            return self.evaluate(node.body, scope)
        try:
            self._run_block(node.body.body, scope)
        except _Return as result:
            return result.value
        return UNDEFINED

    def _bind(self, pattern: Any, value: Any, scope: Scope) -> None:
        kind = pattern.type
        if kind == "Identifier":
            scope.vars[pattern.name] = value
        elif kind == "AssignmentPattern":
            if value is UNDEFINED:
                value = self.evaluate(pattern.right, scope)
            self._bind(pattern.left, value, scope)
        elif kind == "ArrayPattern":
            items = list(iterate(value))
            for i, element in enumerate(pattern.elements or []):
                if element is None:
                    continue
                if element.type == "RestElement":
                    self._bind(element.argument, JSArray(items[i:]), scope)
                else:
                    self._bind(
                        element, items[i] if i < len(items) else UNDEFINED, scope
                    )
        elif kind == "ObjectPattern":
            for prop in pattern.properties or []:
                if prop.type == "RestElement":
                    continue
                key = self._key(prop, scope)
                self._bind(prop.value, self.get(value, key), scope)
        else:
            raise JSError(f"unsupported pattern {kind}")

    def construct(self, fn: Any, args: list[Any]) -> Any:
        if isinstance(fn, Native):
            if fn.construct is not None:
                return fn.construct(args)
            raise JSError(f"{fn.name} is not a constructor")
        if isinstance(fn, Stub):
            return self.call(fn, UNDEFINED, args)
        if not isinstance(fn, JSFunction):
            raise JSError("not a constructor")
        instance = JSObject(proto=self.prototype_of(fn))
        result = self.call(fn, instance, args)
        if _is_object(result) and not isinstance(result, Stub):
            instance = result
        if self.on_construct is not None:
            instance = self.on_construct(fn, instance)
        return instance

    def prototype_of(self, fn: Any) -> JSObject:
        props = fn.props
        if "prototype" not in props:
            props["prototype"] = JSObject({"constructor": fn})
        prototype: JSObject = props["prototype"]
        return prototype

    def _tick(self) -> None:
        self.steps += 1
        if self.steps > self.budget:
            raise TooMuchWorkError("step budget exhausted")

    # statements -------------------------------------------------------------------

    def _run_block(self, statements: list[Any], scope: Scope) -> None:
        for statement in statements:
            self.execute(statement, scope)

    def execute(self, node: Any, scope: Scope) -> None:
        self._tick()
        kind = node.type
        if kind == "ExpressionStatement":
            self.evaluate(node.expression, scope)
        elif kind == "VariableDeclaration":
            for declarator in node.declarations:
                if declarator.init is not None:
                    self._bind(
                        declarator.id, self.evaluate(declarator.init, scope), scope
                    )
                elif declarator.id.type == "Identifier" and node.kind != "var":
                    scope.vars[declarator.id.name] = UNDEFINED
        elif kind == "ReturnStatement":
            raise _Return(
                UNDEFINED
                if node.argument is None
                else self.evaluate(node.argument, scope)
            )
        elif kind == "IfStatement":
            if truthy(self.evaluate(node.test, scope)):
                self.execute(node.consequent, scope)
            elif node.alternate is not None:
                self.execute(node.alternate, scope)
        elif kind == "BlockStatement":
            self._run_block(node.body, scope)
        elif kind in ("FunctionDeclaration", "EmptyStatement", "DebuggerStatement"):
            pass
        elif kind == "ForStatement":
            self._for(node, scope)
        elif kind == "ForInStatement":
            self._for_in(node, scope, of=False)
        elif kind == "ForOfStatement":
            self._for_in(node, scope, of=True)
        elif kind == "WhileStatement":
            while truthy(self.evaluate(node.test, scope)):
                if self._loop_body(node.body, scope, None):
                    break
        elif kind == "DoWhileStatement":
            while True:
                if self._loop_body(node.body, scope, None):
                    break
                if not truthy(self.evaluate(node.test, scope)):
                    break
        elif kind == "ThrowStatement":
            raise JSError(self.evaluate(node.argument, scope))
        elif kind == "TryStatement":
            self._try(node, scope)
        elif kind == "BreakStatement":
            raise _Break(node.label.name if node.label else None)
        elif kind == "ContinueStatement":
            raise _Continue(node.label.name if node.label else None)
        elif kind == "SwitchStatement":
            self._switch(node, scope)
        elif kind == "LabeledStatement":
            try:
                self.execute(node.body, scope)
            except _Break as stop:
                if stop.label != node.label.name:
                    raise
        else:
            raise JSError(f"unsupported statement {kind}")

    def _loop_body(self, body: Any, scope: Scope, label: str | None) -> bool:
        """Run a loop body; True when the loop ends (break)."""
        try:
            self.execute(body, scope)
        except _Break as stop:
            if stop.label not in (None, label):
                raise
            return True
        except _Continue as cont:
            if cont.label not in (None, label):
                raise
        return False

    def _for(self, node: Any, scope: Scope) -> None:
        if node.init is not None:
            if node.init.type == "VariableDeclaration":
                self.execute(node.init, scope)
            else:
                self.evaluate(node.init, scope)
        while node.test is None or truthy(self.evaluate(node.test, scope)):
            if self._loop_body(node.body, scope, None):
                break
            if node.update is not None:
                self.evaluate(node.update, scope)

    def _for_in(self, node: Any, scope: Scope, *, of: bool) -> None:
        target = self.evaluate(node.right, scope)
        if of:
            items = list(iterate(target))
        elif isinstance(target, dict):
            items = list(target.keys())
        elif isinstance(target, (list, str)):
            items = [str(i) for i in range(len(target))]
        else:
            items = []
        left = node.left
        for item in items:
            if left.type == "VariableDeclaration":
                self._bind(left.declarations[0].id, item, scope)
            elif left.type == "Identifier":
                self.assign_name(scope, left.name, item)
            else:
                self._assign(left, item, scope)
            if self._loop_body(node.body, scope, None):
                break

    def _try(self, node: Any, scope: Scope) -> None:
        try:
            self.execute(node.block, scope)
        except JSError as error:
            if isinstance(error, TooMuchWorkError) or node.handler is None:
                raise
            if node.handler.param is not None:
                self._bind(node.handler.param, error.value, scope)
            self.execute(node.handler.body, scope)
        finally:
            if node.finalizer is not None:
                self.execute(node.finalizer, scope)

    def _switch(self, node: Any, scope: Scope) -> None:
        value = self.evaluate(node.discriminant, scope)
        matched = False
        try:
            for case in node.cases:
                if not matched:
                    if case.test is None:
                        continue
                    matched = strict_equals(value, self.evaluate(case.test, scope))
                if matched:
                    self._run_block(case.consequent, scope)
            if not matched:
                default = next((c for c in node.cases if c.test is None), None)
                if default is not None:
                    start = node.cases.index(default)
                    for case in node.cases[start:]:
                        self._run_block(case.consequent, scope)
        except _Break as stop:
            if stop.label is not None:
                raise

    # expressions -----------------------------------------------------------------

    def evaluate(self, node: Any, scope: Scope) -> Any:  # noqa: C901
        self._tick()
        kind = node.type
        if kind == "Literal":
            if getattr(node, "regex", None):
                return _RegExp(node.regex.pattern, node.regex.flags)
            literal = node.value
            return _number(literal) if isinstance(literal, float) else literal
        if kind == "Identifier":
            if node.name == "undefined":
                return UNDEFINED
            return self.lookup(scope, node.name)
        if kind == "ThisExpression":
            return self._this(scope)
        if kind == "MemberExpression":
            target = self.evaluate(node.object, scope)
            return self.get(target, self._member_key(node, scope))
        if kind == "CallExpression":
            return self._call_expression(node, scope)
        if kind == "LogicalExpression":
            left = self.evaluate(node.left, scope)
            if node.operator == "&&":
                return self.evaluate(node.right, scope) if truthy(left) else left
            if node.operator == "||":
                return left if truthy(left) else self.evaluate(node.right, scope)
            return (
                self.evaluate(node.right, scope) if left in (None, UNDEFINED) else left
            )
        if kind == "ConditionalExpression":
            branch = (
                node.consequent
                if truthy(self.evaluate(node.test, scope))
                else (node.alternate)
            )
            return self.evaluate(branch, scope)
        if kind == "BinaryExpression":
            return self.binary(
                node.operator,
                self.evaluate(node.left, scope),
                self.evaluate(node.right, scope),
            )
        if kind == "UnaryExpression":
            return self._unary(node, scope)
        if kind == "AssignmentExpression":
            return self._assignment(node, scope)
        if kind == "SequenceExpression":
            value: Any = UNDEFINED
            for expression in node.expressions:
                value = self.evaluate(expression, scope)
            return value
        if kind == "ObjectExpression":
            return self._object(node, scope)
        if kind == "ArrayExpression":
            items = JSArray()
            for element in node.elements or []:
                if element is None:
                    items.append(UNDEFINED)
                elif element.type == "SpreadElement":
                    items.extend(iterate(self.evaluate(element.argument, scope)))
                else:
                    items.append(self.evaluate(element, scope))
            return items
        if kind in ("FunctionExpression", "ArrowFunctionExpression"):
            return self.make_function(node, scope)
        if kind == "NewExpression":
            fn = self.evaluate(node.callee, scope)
            return self.construct(fn, self._arguments(node.arguments, scope))
        if kind == "UpdateExpression":
            return self._update(node, scope)
        if kind == "TemplateLiteral":
            parts = []
            for i, quasi in enumerate(node.quasis):
                parts.append(quasi.value.cooked)
                if i < len(node.expressions):
                    parts.append(js_str(self.evaluate(node.expressions[i], scope)))
            return "".join(parts)
        raise JSError(f"unsupported expression {kind}")

    def _member_key(self, node: Any, scope: Scope) -> Any:
        if node.computed:
            return self.evaluate(node.property, scope)
        return node.property.name

    def _arguments(self, nodes: list[Any], scope: Scope) -> list[Any]:
        args: list[Any] = []
        for arg in nodes or []:
            if arg.type == "SpreadElement":
                args.extend(iterate(self.evaluate(arg.argument, scope)))
            else:
                args.append(self.evaluate(arg, scope))
        return args

    def _call_expression(self, node: Any, scope: Scope) -> Any:
        callee = node.callee
        if callee.type == "MemberExpression":
            this = self.evaluate(callee.object, scope)
            fn = self.get(this, self._member_key(callee, scope))
        else:
            this = UNDEFINED
            fn = self.evaluate(callee, scope)
        if not isinstance(fn, (Native, JSFunction, Stub)):
            raise JSError(f"{self.code.source(callee)[:80]} is not a function")
        return self.call(fn, this, self._arguments(node.arguments, scope))

    def _object(self, node: Any, scope: Scope) -> JSObject:
        obj = JSObject(proto=_OBJECT_PROTO)
        for prop in node.properties or []:
            if prop.type == "SpreadElement":
                source = self.evaluate(prop.argument, scope)
                if isinstance(source, dict):
                    obj.update(source)
                continue
            key = self._key(prop, scope)
            if prop.kind in ("get", "set"):
                continue  # accessors are not used by the pages
            obj[js_str(key)] = self.evaluate(prop.value, scope)
        return obj

    def _key(self, prop: Any, scope: Scope) -> Any:
        if prop.computed:
            return self.evaluate(prop.key, scope)
        if prop.key.type == "Identifier":
            return prop.key.name
        return js_str(prop.key.value)

    def _unary(self, node: Any, scope: Scope) -> Any:
        operator = node.operator
        if operator == "typeof":
            if node.argument.type == "Identifier":
                return type_of(self.lookup(scope, node.argument.name))
            return type_of(self.evaluate(node.argument, scope))
        if operator == "delete":
            if node.argument.type == "MemberExpression":
                target = self.evaluate(node.argument.object, scope)
                key = self._member_key(node.argument, scope)
                if isinstance(target, dict):
                    target.pop(js_str(key), None)
            return True
        value = self.evaluate(node.argument, scope)
        if operator == "!":
            return not truthy(value)
        if operator == "-":
            return _number(-to_number(value))
        if operator == "+":
            return to_number(value)
        if operator == "void":
            return UNDEFINED
        if operator == "~":
            return ~_int32(value)
        raise JSError(f"unsupported operator {operator}")

    def binary(self, operator: str, left: Any, right: Any) -> Any:  # noqa: C901
        if operator == "+":
            if isinstance(left, str) or isinstance(right, str):
                return js_str(left) + js_str(right)
            if _is_object(left) or _is_object(right):
                return js_str(left) + js_str(right)
            return _number(to_number(left) + to_number(right))
        if operator in ("-", "*", "/", "%", "**"):
            a, b = to_number(left), to_number(right)
            try:
                if operator == "-":
                    return _number(a - b)
                if operator == "*":
                    return _number(a * b)
                if operator == "/":
                    if b == 0:
                        if a == 0 or math.isnan(a):
                            return math.nan
                        return (
                            math.inf
                            if (a > 0) == (math.copysign(1, b) > 0)
                            else -math.inf
                        )
                    return _number(a / b)
                if operator == "%":
                    if b == 0 or math.isinf(a):
                        return math.nan
                    return _number(math.fmod(a, b))
                return _number(a**b)
            except OverflowError, TypeError:
                return math.nan
        if operator == "===":
            return strict_equals(left, right)
        if operator == "!==":
            return not strict_equals(left, right)
        if operator == "==":
            return loose_equals(left, right)
        if operator == "!=":
            return not loose_equals(left, right)
        if operator in ("<", ">", "<=", ">="):
            if isinstance(left, str) and isinstance(right, str):
                x: Any = left
                y: Any = right
            else:
                x, y = to_number(left), to_number(right)
                if math.isnan(x) or math.isnan(y):
                    return False
            return {
                "<": x < y,
                ">": x > y,
                "<=": x <= y,
                ">=": x >= y,
            }[operator]
        if operator == "&":
            return _int32(left) & _int32(right)
        if operator == "|":
            return _int32(_int32(left) | _int32(right))
        if operator == "^":
            return _int32(_int32(left) ^ _int32(right))
        if operator == "<<":
            return _int32(_int32(left) << (_int32(right) & 31))
        if operator == ">>":
            return _int32(left) >> (_int32(right) & 31)
        if operator == ">>>":
            return (_int32(left) & 0xFFFFFFFF) >> (_int32(right) & 31)
        if operator == "in":
            if isinstance(right, dict):
                return js_str(left) in right or self.get(right, left) is not UNDEFINED
            if isinstance(right, list):
                return left == "length" or (
                    isinstance(to_number(left), int)
                    and 0 <= to_number(left) < len(right)
                )
            return False
        if operator == "instanceof":
            return self._instance_of(left, right)
        raise JSError(f"unsupported operator {operator}")

    def _instance_of(self, value: Any, fn: Any) -> bool:
        if isinstance(fn, Native):
            checks = {
                "Array": lambda v: isinstance(v, list),
                "Object": lambda v: _is_object(v),
                "Function": lambda v: isinstance(v, (JSFunction, Native)),
                "Set": lambda v: isinstance(v, JSSet),
                "Map": lambda v: isinstance(v, JSMap),
                "Promise": lambda v: isinstance(v, Promise),
            }
            check = checks.get(fn.name)
            return bool(check(value)) if check else False
        if not isinstance(fn, JSFunction) or not isinstance(value, JSObject):
            return False
        prototype = fn.props.get("prototype")
        current = value.proto
        while current is not None:
            if current is prototype:
                return True
            current = getattr(current, "proto", None)
        return False

    def _assignment(self, node: Any, scope: Scope) -> Any:
        if node.operator == "=":
            value = self.evaluate(node.right, scope)
        else:
            current = self.evaluate(node.left, scope)
            operator = node.operator[:-1]
            if operator in ("&&", "||", "??"):
                keep = {
                    "&&": not truthy(current),
                    "||": truthy(current),
                    "??": current not in (None, UNDEFINED),
                }[operator]
                if keep:
                    return current
                value = self.evaluate(node.right, scope)
            else:
                value = self.binary(operator, current, self.evaluate(node.right, scope))
        self._assign(node.left, value, scope)
        return value

    def _assign(self, target: Any, value: Any, scope: Scope) -> None:
        if target.type == "Identifier":
            self.assign_name(scope, target.name, value)
        elif target.type == "MemberExpression":
            obj = self.evaluate(target.object, scope)
            self.set(obj, self._member_key(target, scope), value)
        else:
            self._bind_assign(target, value, scope)

    def _bind_assign(self, pattern: Any, value: Any, scope: Scope) -> None:
        if pattern.type == "ArrayPattern":
            items = list(iterate(value))
            for i, element in enumerate(pattern.elements or []):
                if element is not None:
                    self._assign(
                        element, items[i] if i < len(items) else UNDEFINED, scope
                    )
        elif pattern.type == "ObjectPattern":
            for prop in pattern.properties or []:
                self._assign(prop.value, self.get(value, self._key(prop, scope)), scope)
        else:
            raise JSError(f"unsupported assignment target {pattern.type}")

    def _update(self, node: Any, scope: Scope) -> Any:
        old = to_number(self.evaluate(node.argument, scope))
        new = _number(old + 1 if node.operator == "++" else old - 1)
        self._assign(node.argument, new, scope)
        return new if node.prefix else old

    # properties --------------------------------------------------------------------

    def get(self, target: Any, key: Any) -> Any:  # noqa: C901
        if target is UNDEFINED or target is None:
            raise JSError(f"Cannot read properties of {js_str(target)} ({js_str(key)})")
        if isinstance(target, Stub):
            name = js_str(key)
            if self.stub_member is not None:
                return self.stub_member(target, name)
            return Stub((*target.path, name))
        if isinstance(target, list):
            if isinstance(key, (int, float)) and not isinstance(key, bool):
                index = int(key) if float(key).is_integer() else -1
                value = target[index] if 0 <= index < len(target) else UNDEFINED
                return UNDEFINED if value is HOLE else value
            name = js_str(key)
            if name == "length":
                return len(target)
            if name.isdigit():
                index = int(name)
                value = target[index] if index < len(target) else UNDEFINED
                return UNDEFINED if value is HOLE else value
            return _ARRAY_METHODS.get(name) or _OBJECT_METHODS.get(name, UNDEFINED)
        if isinstance(target, dict):
            name = js_str(key)
            if name in target:
                return target[name]
            proto = getattr(target, "proto", None)
            while proto is not None:
                if isinstance(proto, dict) and name in proto:
                    return proto[name]
                proto = getattr(proto, "proto", None)
            return _OBJECT_METHODS.get(name, UNDEFINED)
        if isinstance(target, str):
            if isinstance(key, (int, float)) and not isinstance(key, bool):
                index = int(key)
                return target[index] if 0 <= index < len(target) else UNDEFINED
            name = js_str(key)
            if name == "length":
                return len(target)
            return _STRING_METHODS.get(name, UNDEFINED)
        if isinstance(target, bool):
            return _OBJECT_METHODS.get(js_str(key), UNDEFINED)
        if isinstance(target, (int, float)):
            return _NUMBER_METHODS.get(js_str(key), UNDEFINED)
        if isinstance(target, (JSFunction, Native)):
            name = js_str(key)
            if name in target.props:
                return target.props[name]
            if name == "prototype" and isinstance(target, JSFunction):
                return self.prototype_of(target)
            if name == "name":
                return getattr(target, "name", "") if isinstance(target, Native) else ""
            return _FUNCTION_METHODS.get(name, UNDEFINED)
        if isinstance(target, JSSet):
            name = js_str(key)
            if name == "size":
                return len(target.items)
            return _SET_METHODS.get(name, UNDEFINED)
        if isinstance(target, JSMap):
            name = js_str(key)
            if name == "size":
                return len(target.items)
            return _MAP_METHODS.get(name, UNDEFINED)
        if isinstance(target, Promise):
            return _PROMISE_METHODS.get(js_str(key), UNDEFINED)
        if isinstance(target, Element):
            name = js_str(key)
            return {"props": target.props, "type": target.type, "key": target.key}.get(
                name, UNDEFINED
            )
        if isinstance(target, _RegExp):
            return _REGEXP_METHODS.get(js_str(key), UNDEFINED)
        return UNDEFINED

    def set(self, target: Any, key: Any, value: Any) -> None:
        if target is UNDEFINED or target is None:
            raise JSError(f"Cannot set properties of {js_str(target)}")
        if isinstance(target, list):
            if js_str(key) == "length":
                length = int(to_number(value))
                del target[length:]
                target.extend([HOLE] * (length - len(target)))
                return
            number = to_number(key) if not isinstance(key, (int, float)) else key
            if isinstance(number, (int, float)) and float(number).is_integer():
                index = int(number)
                if index >= len(target):
                    target.extend([HOLE] * (index + 1 - len(target)))
                target[index] = value
            return
        if isinstance(target, dict):
            target[js_str(key)] = value
        elif isinstance(target, (JSFunction, Native)):
            target.props[js_str(key)] = value


_MISSING = object()


class _RegExp:
    """A regular expression literal (the parts the pages use)."""

    def __init__(self, pattern: str, flags: str) -> None:
        self.flags = flags
        python = pattern.replace("(?<", "(?P<") if "(?<" in pattern else pattern
        python = python.replace("\\/", "/")
        self.regex = re.compile(python, re.IGNORECASE if "i" in flags else 0)


# Built-in functions ---------------------------------------------------------------


def _native(name: str) -> Callable[[Callable[..., Any]], Native]:
    def wrap(fn: Callable[..., Any]) -> Native:
        return Native(fn, name)

    return wrap


def _arg(args: list[Any], index: int) -> Any:
    return args[index] if index < len(args) else UNDEFINED


def _callback(rt: Interpreter, fn: Any) -> Callable[..., Any]:
    def run(*args: Any) -> Any:
        return rt.call(fn, UNDEFINED, list(args))

    return run


_OBJECT_PROTO = None  # objects get no shared prototype (methods are looked up)


_CTX = threading.local()


def _rt() -> Interpreter:
    rt: Interpreter = _CTX.rt
    return rt


def _list_method(name: str, fn: Callable[[list[Any], list[Any]], Any]) -> Native:
    def run(this: Any, args: list[Any]) -> Any:
        if not isinstance(this, list):
            this = JSArray(iterate(this))
        return fn(this, args)

    return Native(run, name)


def _present(items: list[Any]) -> list[tuple[int, Any]]:
    """Entries of an array without the gaps (as map/forEach see them)."""
    return [(i, v) for i, v in enumerate(list(items)) if v is not HOLE]


def _map(this: list[Any], args: list[Any]) -> Any:
    call = _callback(_rt(), args[0])
    result = JSArray([HOLE] * len(this))
    for i, v in _present(this):
        result[i] = call(v, i, this)
    return result


def _filter(this: list[Any], args: list[Any]) -> Any:
    call = _callback(_rt(), args[0])
    return JSArray(v for i, v in _present(this) if truthy(call(v, i, this)))


def _for_each(this: list[Any], args: list[Any]) -> Any:
    call = _callback(_rt(), args[0])
    for i, v in _present(this):
        call(v, i, this)
    return UNDEFINED


def _reduce(this: list[Any], args: list[Any]) -> Any:
    call = _callback(_rt(), args[0])
    items = _present(this)
    if len(args) > 1:
        acc = args[1]
    else:
        if not items:
            raise JSError("Reduce of empty array with no initial value")
        acc = items.pop(0)[1]
    for i, v in items:
        acc = call(acc, v, i, this)
    return acc


def _find(this: list[Any], args: list[Any]) -> Any:
    call = _callback(_rt(), args[0])
    for i, v in enumerate(list(this)):
        v = UNDEFINED if v is HOLE else v
        if truthy(call(v, i, this)):
            return v
    return UNDEFINED


def _find_index(this: list[Any], args: list[Any]) -> Any:
    call = _callback(_rt(), args[0])
    for i, v in enumerate(list(this)):
        if truthy(call(v, i, this)):
            return i
    return -1


def _some(this: list[Any], args: list[Any]) -> Any:
    call = _callback(_rt(), args[0])
    return any(truthy(call(v, i, this)) for i, v in _present(this))


def _every(this: list[Any], args: list[Any]) -> Any:
    call = _callback(_rt(), args[0])
    return all(truthy(call(v, i, this)) for i, v in _present(this))


def _index_of(this: list[Any], args: list[Any]) -> Any:
    wanted = _arg(args, 0)
    return next((i for i, v in enumerate(this) if strict_equals(v, wanted)), -1)


def _includes(this: Any, args: list[Any]) -> Any:
    wanted = _arg(args, 0)
    if isinstance(this, str):
        return js_str(wanted) in this
    return any(
        strict_equals(v, wanted)
        or (isinstance(v, float) and isinstance(wanted, float) and math.isnan(v))
        for v in this
    )


def _slice_bounds(length: int, args: list[Any]) -> tuple[int, int]:
    def bound(value: Any, default: int) -> int:
        if value is UNDEFINED:
            return default
        number = to_number(value)
        if isinstance(number, float) and math.isnan(number):
            return 0
        index = int(number)
        if index < 0:
            index = max(0, length + index)
        return min(index, length)

    return bound(_arg(args, 0), 0), bound(_arg(args, 1), length)


def _slice(this: Any, args: list[Any]) -> Any:
    start, end = _slice_bounds(len(this), args)
    return this[start:end] if isinstance(this, str) else JSArray(this[start:end])


def _splice(this: list[Any], args: list[Any]) -> Any:
    start, _ = _slice_bounds(len(this), [_arg(args, 0)])
    count = len(this) - start if len(args) < 2 else max(0, int(to_number(args[1])))
    removed = JSArray(this[start : start + count])
    this[start : start + count] = args[2:]
    return removed


def _push(this: list[Any], args: list[Any]) -> Any:
    this.extend(args)
    return len(this)


def _concat(this: Any, args: list[Any]) -> Any:
    if isinstance(this, str):
        return this + "".join(js_str(a) for a in args)
    result = JSArray(this)
    for arg in args:
        if isinstance(arg, list):
            result.extend(arg)
        else:
            result.append(arg)
    return result


def _join(this: list[Any], args: list[Any]) -> Any:
    separator = "," if _arg(args, 0) is UNDEFINED else js_str(args[0])
    return separator.join("" if v in (None, UNDEFINED) else js_str(v) for v in this)


def _sort(this: list[Any], args: list[Any]) -> Any:
    import functools

    compare = _arg(args, 0)
    if compare is UNDEFINED:
        this.sort(key=js_str)
    else:
        call = _callback(_rt(), compare)

        def cmp(a: Any, b: Any) -> int:
            result = to_number(call(a, b))
            return -1 if result < 0 else (1 if result > 0 else 0)

        this.sort(key=functools.cmp_to_key(cmp))
    return this


def _reverse(this: list[Any], args: list[Any]) -> Any:
    this.reverse()
    return this


def _pop(this: list[Any], args: list[Any]) -> Any:
    return this.pop() if this else UNDEFINED


def _shift(this: list[Any], args: list[Any]) -> Any:
    return this.pop(0) if this else UNDEFINED


def _unshift(this: list[Any], args: list[Any]) -> Any:
    this[0:0] = args
    return len(this)


def _fill(this: list[Any], args: list[Any]) -> Any:
    start, end = _slice_bounds(len(this), args[1:])
    for i in range(start, end):
        this[i] = _arg(args, 0)
    return this


def _flat(this: list[Any], args: list[Any]) -> Any:
    result = JSArray()
    for v in this:
        if isinstance(v, list):
            result.extend(v)
        else:
            result.append(v)
    return result


_ARRAY_METHODS: dict[str, Any] = {
    name: _list_method(name, fn)
    for name, fn in {
        "map": _map,
        "filter": _filter,
        "forEach": _for_each,
        "reduce": _reduce,
        "find": _find,
        "findIndex": _find_index,
        "some": _some,
        "every": _every,
        "indexOf": _index_of,
        "includes": _includes,
        "slice": _slice,
        "splice": _splice,
        "push": _push,
        "concat": _concat,
        "join": _join,
        "sort": _sort,
        "reverse": _reverse,
        "pop": _pop,
        "shift": _shift,
        "unshift": _unshift,
        "fill": _fill,
        "flat": _flat,
    }.items()
}


def _string_method(name: str, fn: Callable[[str, list[Any]], Any]) -> Native:
    def run(this: Any, args: list[Any]) -> Any:
        return fn(js_str(this), args)

    return Native(run, name)


def _replace(this: str, args: list[Any]) -> Any:
    pattern, replacement = _arg(args, 0), _arg(args, 1)
    if isinstance(pattern, _RegExp):
        count = 0 if "g" in pattern.flags else 1
        if isinstance(replacement, (JSFunction, Native)):
            call = _callback(_rt(), replacement)
            return pattern.regex.sub(
                lambda m: js_str(call(m.group(0), *m.groups())), this, count=count
            )
        text = js_str(replacement).replace("$&", "\\g<0>")
        text = re.sub(r"\$(\d)", r"\\\1", text)
        return pattern.regex.sub(text, this, count=count)
    needle = js_str(pattern)
    if isinstance(replacement, (JSFunction, Native)):
        if needle not in this:
            return this
        value = js_str(_rt().call(replacement, UNDEFINED, [needle]))
        return this.replace(needle, value, 1)
    return this.replace(needle, js_str(replacement), 1)


def _split(this: str, args: list[Any]) -> Any:
    separator = _arg(args, 0)
    if separator is UNDEFINED:
        return JSArray([this])
    if isinstance(separator, _RegExp):
        return JSArray(separator.regex.split(this))
    separator = js_str(separator)
    if separator == "":
        return JSArray(list(this))
    return JSArray(this.split(separator))


def _pad(left: bool) -> Callable[[str, list[Any]], Any]:
    def run(this: str, args: list[Any]) -> Any:
        width = int(to_number(_arg(args, 0)))
        fill = " " if _arg(args, 1) is UNDEFINED else js_str(args[1])
        if len(this) >= width or not fill:
            return this
        padding = (fill * width)[: width - len(this)]
        return padding + this if left else this + padding

    return run


def _substring(this: str, args: list[Any]) -> Any:
    def bound(value: Any, default: int) -> int:
        if value is UNDEFINED:
            return default
        number = to_number(value)
        return 0 if math.isnan(number) else max(0, min(len(this), int(number)))

    start, end = bound(_arg(args, 0), 0), bound(_arg(args, 1), len(this))
    return this[min(start, end) : max(start, end)]


def _substr(this: str, args: list[Any]) -> Any:
    start = int(to_number(_arg(args, 0)) or 0)
    if start < 0:
        start = max(0, len(this) + start)
    length = len(this) if _arg(args, 1) is UNDEFINED else int(to_number(args[1]))
    return this[start : start + max(0, length)]


def _match(this: str, args: list[Any]) -> Any:
    pattern = _arg(args, 0)
    regex = (
        pattern.regex if isinstance(pattern, _RegExp) else re.compile(js_str(pattern))
    )
    if isinstance(pattern, _RegExp) and "g" in pattern.flags:
        found = [m.group(0) for m in regex.finditer(this)]
        return JSArray(found) if found else None
    match = regex.search(this)
    if match is None:
        return None
    return JSArray(
        [match.group(0), *(g if g is not None else UNDEFINED for g in match.groups())]
    )


_STRING_METHODS: dict[str, Any] = {
    name: _string_method(name, fn)
    for name, fn in {
        "replace": _replace,
        "split": _split,
        "toLowerCase": lambda s, a: s.lower(),
        "toUpperCase": lambda s, a: s.upper(),
        "trim": lambda s, a: s.strip(),
        "slice": _slice,
        "substring": _substring,
        "substr": _substr,
        "indexOf": lambda s, a: s.find(js_str(_arg(a, 0))),
        "lastIndexOf": lambda s, a: s.rfind(js_str(_arg(a, 0))),
        "includes": lambda s, a: js_str(_arg(a, 0)) in s,
        "startsWith": lambda s, a: s.startswith(js_str(_arg(a, 0))),
        "endsWith": lambda s, a: s.endswith(js_str(_arg(a, 0))),
        "charAt": lambda s, a: (
            s[int(to_number(_arg(a, 0)) or 0)]
            if 0 <= int(to_number(_arg(a, 0)) or 0) < len(s)
            else ""
        ),
        "charCodeAt": lambda s, a: (
            ord(s[int(to_number(_arg(a, 0)) or 0)])
            if 0 <= int(to_number(_arg(a, 0)) or 0) < len(s)
            else math.nan
        ),
        "concat": _concat,
        "padStart": _pad(True),
        "padEnd": _pad(False),
        "match": _match,
        "toString": lambda s, a: s,
        "repeat": lambda s, a: s * int(to_number(_arg(a, 0))),
    }.items()
}


def _to_fixed(this: Any, args: list[Any]) -> Any:
    digits = int(to_number(_arg(args, 0)) or 0)
    number = to_number(this)
    return f"{number:.{digits}f}"


def _number_to_string(this: Any, args: list[Any]) -> Any:
    radix = _arg(args, 0)
    number = to_number(this)
    if radix is UNDEFINED or int(to_number(radix)) == 10:
        return js_str(number)
    base = int(to_number(radix))
    value = int(number)
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    if value == 0:
        return "0"
    sign = "-" if value < 0 else ""
    value = abs(value)
    out = ""
    while value:
        value, rest = divmod(value, base)
        out = digits[rest] + out
    return sign + out


_NUMBER_METHODS: dict[str, Any] = {
    "toFixed": Native(_to_fixed, "toFixed"),
    "toString": Native(_number_to_string, "toString"),
    "valueOf": Native(lambda this, args: this, "valueOf"),
}


def _has_own(this: Any, args: list[Any]) -> Any:
    key = js_str(_arg(args, 0))
    if isinstance(this, dict):
        return key in this
    if isinstance(this, list):
        return key == "length" or (key.isdigit() and int(key) < len(this))
    return False


_OBJECT_METHODS: dict[str, Any] = {
    "hasOwnProperty": Native(_has_own, "hasOwnProperty"),
    "toString": Native(lambda this, args: js_str(this), "toString"),
    "valueOf": Native(lambda this, args: this, "valueOf"),
}


def _call(this: Any, args: list[Any]) -> Any:
    return _rt().call(this, _arg(args, 0), args[1:])


def _apply(this: Any, args: list[Any]) -> Any:
    extra = _arg(args, 1)
    return _rt().call(
        this, _arg(args, 0), list(extra) if isinstance(extra, list) else []
    )


def _bind_fn(this: Any, args: list[Any]) -> Any:
    target, bound_this, bound = this, _arg(args, 0), list(args[1:])
    return Native(
        lambda _this, more: _rt().call(target, bound_this, bound + more), "bound"
    )


_FUNCTION_METHODS: dict[str, Any] = {
    "call": Native(_call, "call"),
    "apply": Native(_apply, "apply"),
    "bind": Native(_bind_fn, "bind"),
    "toString": Native(lambda this, args: "function", "toString"),
}


def _set_add(this: Any, args: list[Any]) -> Any:
    this.add(_arg(args, 0))
    return this


def _set_has(this: Any, args: list[Any]) -> Any:
    return any(strict_equals(v, _arg(args, 0)) for v in this.items)


def _set_delete(this: Any, args: list[Any]) -> Any:
    for i, v in enumerate(this.items):
        if strict_equals(v, _arg(args, 0)):
            del this.items[i]
            return True
    return False


def _set_for_each(this: Any, args: list[Any]) -> Any:
    call = _callback(_rt(), args[0])
    for v in list(this.items):
        call(v, v, this)
    return UNDEFINED


_SET_METHODS: dict[str, Any] = {
    "add": Native(_set_add, "add"),
    "has": Native(_set_has, "has"),
    "delete": Native(_set_delete, "delete"),
    "forEach": Native(_set_for_each, "forEach"),
    "values": Native(lambda this, args: JSArray(this.items), "values"),
}


def _map_get(this: Any, args: list[Any]) -> Any:
    pair = this.find(_arg(args, 0))
    return pair[1] if pair else UNDEFINED


def _map_set(this: Any, args: list[Any]) -> Any:
    pair = this.find(_arg(args, 0))
    if pair:
        pair[1] = _arg(args, 1)
    else:
        this.items.append([_arg(args, 0), _arg(args, 1)])
    return this


_MAP_METHODS: dict[str, Any] = {
    "get": Native(_map_get, "get"),
    "set": Native(_map_set, "set"),
    "has": Native(lambda this, args: this.find(_arg(args, 0)) is not None, "has"),
    "forEach": Native(
        lambda this, args: (
            [_rt().call(args[0], UNDEFINED, [v, k, this]) for k, v in list(this.items)]
            and UNDEFINED
        ),
        "forEach",
    ),
}


def _settle(fn: Any, value: Any) -> Promise:
    try:
        result = _rt().call(fn, UNDEFINED, [value])
    except JSError as error:
        if isinstance(error, TooMuchWorkError):
            raise
        return Promise(error=error)
    return result if isinstance(result, Promise) else Promise(result)


def _then(this: Any, args: list[Any]) -> Any:
    on_done, on_error = _arg(args, 0), _arg(args, 1)
    if this.error is None:
        return _settle(on_done, this.value) if on_done is not UNDEFINED else this
    if on_error is not UNDEFINED:
        return _settle(on_error, this.error.value)
    return this


def _catch(this: Any, args: list[Any]) -> Any:
    if this.error is not None and _arg(args, 0) is not UNDEFINED:
        return _settle(args[0], this.error.value)
    return this


_PROMISE_METHODS: dict[str, Any] = {
    "then": Native(_then, "then"),
    "catch": Native(_catch, "catch"),
    "finally": Native(
        lambda this, args: (_rt().call(args[0], UNDEFINED, []), this)[1], "finally"
    ),
}

_REGEXP_METHODS: dict[str, Any] = {
    "test": Native(
        lambda this, args: this.regex.search(js_str(_arg(args, 0))) is not None, "test"
    ),
    "exec": Native(lambda this, args: _match(js_str(_arg(args, 0)), [this]), "exec"),
}


def _parse_int(this: Any, args: list[Any]) -> Any:
    text = js_str(_arg(args, 0)).strip()
    radix = _arg(args, 1)
    base = 10 if radix is UNDEFINED else int(to_number(radix)) or 10
    sign = -1 if text.startswith("-") else 1
    text = text.lstrip("+-")
    if base == 16 and text.lower().startswith("0x"):
        text = text[2:]
    elif radix is UNDEFINED and text.lower().startswith("0x"):
        base, text = 16, text[2:]
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"[:base]
    end = 0
    while end < len(text) and text[end].lower() in digits:
        end += 1
    if end == 0:
        return math.nan
    return sign * int(text[:end], base)


def _parse_float(this: Any, args: list[Any]) -> Any:
    match = re.match(r"\s*[+-]?(\d+\.?\d*([eE][+-]?\d+)?|\.\d+)", js_str(_arg(args, 0)))
    return _number(float(match.group(0))) if match else math.nan


def _array_from(this: Any, args: list[Any]) -> Any:
    source = _arg(args, 0)
    if isinstance(source, dict) and "length" in source:
        items = [source.get(str(i), UNDEFINED) for i in range(int(source["length"]))]
    else:
        items = list(iterate(source))
    if _arg(args, 1) is not UNDEFINED:
        call = _callback(_rt(), args[1])
        items = [call(v, i) for i, v in enumerate(items)]
    return JSArray(items)


def _object_keys(this: Any, args: list[Any]) -> Any:
    target = _arg(args, 0)
    if isinstance(target, dict):
        return JSArray(target.keys())
    if isinstance(target, (list, str)):
        return JSArray(str(i) for i in range(len(target)))
    return JSArray()


def _object_assign(this: Any, args: list[Any]) -> Any:
    target = _arg(args, 0)
    for source in args[1:]:
        if isinstance(source, dict) and isinstance(target, dict):
            target.update(source)
    return target


def _define_property(this: Any, args: list[Any]) -> Any:
    target, key, descriptor = _arg(args, 0), _arg(args, 1), _arg(args, 2)
    if isinstance(descriptor, dict) and "value" in descriptor:
        _rt().set(target, key, descriptor["value"])
    return target


def _define_properties(this: Any, args: list[Any]) -> Any:
    target, descriptors = _arg(args, 0), _arg(args, 1)
    if isinstance(descriptors, dict):
        for key, descriptor in descriptors.items():
            _define_property(UNDEFINED, [target, key, descriptor])
    return target


def _object_create(this: Any, args: list[Any]) -> Any:
    proto = _arg(args, 0)
    obj = JSObject(proto=proto if isinstance(proto, dict) else None)
    _define_properties(UNDEFINED, [obj, _arg(args, 1)])
    return obj


def _set_prototype(this: Any, args: list[Any]) -> Any:
    target, proto = _arg(args, 0), _arg(args, 1)
    if isinstance(target, JSObject):
        target.proto = proto if isinstance(proto, dict) else None
    return target


def _get_prototype(this: Any, args: list[Any]) -> Any:
    target = _arg(args, 0)
    return getattr(target, "proto", None) if isinstance(target, JSObject) else None


def _descriptor(this: Any, args: list[Any]) -> Any:
    target, key = _arg(args, 0), js_str(_arg(args, 1))
    if isinstance(target, dict) and key in target:
        return JSObject(
            value=target[key], enumerable=True, writable=True, configurable=True
        )
    return UNDEFINED


def _json_parse(this: Any, args: list[Any]) -> Any:
    try:
        return to_js(json.loads(js_str(_arg(args, 0))))
    except ValueError as error:
        raise JSError(f"JSON.parse: {error}") from error


def _json_stringify(this: Any, args: list[Any]) -> Any:
    value = _arg(args, 0)
    if value is UNDEFINED:
        return UNDEFINED
    return json.dumps(to_python(value), separators=(",", ":"))


def _math(fn: Callable[..., Any]) -> Native:
    def run(this: Any, args: list[Any]) -> Any:
        numbers = [to_number(a) for a in args]
        try:
            return _number(fn(*numbers))
        except ValueError, OverflowError, TypeError:
            return math.nan

    return Native(run)


def _round(value: float) -> Any:
    if math.isnan(value) or math.isinf(value):
        return value
    return math.floor(value + 0.5)


def _min(*values: float) -> Any:
    if any(math.isnan(v) for v in values):
        return math.nan
    return min(values) if values else math.inf


def _max(*values: float) -> Any:
    if any(math.isnan(v) for v in values):
        return math.nan
    return max(values) if values else -math.inf


def _error_class(name: str) -> Native:
    def construct(args: list[Any]) -> Any:
        return JSObject(name=name, message=js_str(_arg(args, 0)) if args else "")

    return Native(lambda this, args: construct(args), name, construct)


def _promise_class() -> Native:
    def construct(args: list[Any]) -> Any:
        holder: dict[str, Any] = {"value": UNDEFINED, "error": None}
        resolve = Native(lambda this, a: holder.__setitem__("value", _arg(a, 0)))
        reject = Native(
            lambda this, a: holder.__setitem__("error", JSError(_arg(a, 0)))
        )
        try:
            _rt().call(_arg(args, 0), UNDEFINED, [resolve, reject])
        except JSError as error:
            holder["error"] = error
        value = holder["value"]
        if isinstance(value, Promise):
            return value
        return Promise(value, holder["error"])

    promise = Native(lambda this, args: construct(args), "Promise", construct)
    promise.props["resolve"] = Native(
        lambda this, args: (
            args[0] if args and isinstance(args[0], Promise) else Promise(_arg(args, 0))
        )
    )
    promise.props["reject"] = Native(
        lambda this, args: Promise(error=JSError(_arg(args, 0)))
    )

    def all_settled(this: Any, args: list[Any]) -> Any:
        values = JSArray()
        for item in iterate(_arg(args, 0)):
            if isinstance(item, Promise):
                if item.error is not None:
                    return item
                values.append(item.value)
            else:
                values.append(item)
        return Promise(values)

    promise.props["all"] = Native(all_settled)
    return promise


def _builtins(rt: Interpreter) -> dict[str, Any]:
    def construct_set(args: list[Any]) -> Any:
        return JSSet(_arg(args, 0))

    def construct_map(args: list[Any]) -> Any:
        mapping = JSMap()
        for pair in iterate(_arg(args, 0)) if args else []:
            mapping.items.append([pair[0], pair[1]])
        return mapping

    def construct_array(args: list[Any]) -> Any:
        if len(args) == 1 and isinstance(args[0], (int, float)):
            return JSArray([HOLE] * int(args[0]))
        return JSArray(args)

    def construct_object(args: list[Any]) -> Any:
        value = _arg(args, 0)
        return value if isinstance(value, dict) else JSObject()

    array = Native(lambda this, args: construct_array(args), "Array", construct_array)
    array.props.update(
        isArray=Native(lambda this, args: isinstance(_arg(args, 0), list)),
        **{"from": Native(_array_from)},
        of=Native(lambda this, args: JSArray(args)),
    )
    obj = Native(lambda this, args: construct_object(args), "Object", construct_object)
    obj.props.update(
        keys=Native(_object_keys),
        values=Native(
            lambda this, args: (
                JSArray(_arg(args, 0).values())
                if isinstance(_arg(args, 0), dict)
                else JSArray()
            )
        ),
        entries=Native(
            lambda this, args: (
                JSArray(JSArray([k, v]) for k, v in _arg(args, 0).items())
                if isinstance(_arg(args, 0), dict)
                else JSArray()
            )
        ),
        assign=Native(_object_assign),
        freeze=Native(lambda this, args: _arg(args, 0)),
        seal=Native(lambda this, args: _arg(args, 0)),
        defineProperty=Native(_define_property),
        defineProperties=Native(_define_properties),
        create=Native(_object_create),
        setPrototypeOf=Native(_set_prototype),
        getPrototypeOf=Native(_get_prototype),
        getOwnPropertySymbols=Native(lambda this, args: JSArray()),
        getOwnPropertyNames=Native(_object_keys),
        getOwnPropertyDescriptor=Native(_descriptor),
        getOwnPropertyDescriptors=Native(
            lambda this, args: (
                JSObject(
                    {k: _descriptor(UNDEFINED, [args[0], k]) for k in _arg(args, 0)}
                )
                if isinstance(_arg(args, 0), dict)
                else JSObject()
            )
        ),
    )
    obj.props["is"] = Native(
        lambda this, args: strict_equals(_arg(args, 0), _arg(args, 1))
    )
    obj.props["prototype"] = JSObject(_OBJECT_METHODS)
    math_obj = JSObject(
        min=_math(_min),
        max=_math(_max),
        abs=_math(abs),
        round=_math(_round),
        floor=_math(math.floor),
        ceil=_math(math.ceil),
        sqrt=_math(math.sqrt),
        pow=_math(lambda a, b: a**b),
        trunc=_math(math.trunc),
        sign=_math(lambda a: (a > 0) - (a < 0)),
        sin=_math(math.sin),
        cos=_math(math.cos),
        atan2=_math(math.atan2),
        log=_math(math.log),
        random=Native(lambda this, args: 0.5),
        PI=math.pi,
        E=math.e,
    )
    number = Native(
        lambda this, args: to_number(_arg(args, 0)) if args else 0,
        "Number",
        lambda args: to_number(_arg(args, 0)) if args else 0,
    )
    number.props.update(
        isNaN=Native(
            lambda this, args: isinstance(_arg(args, 0), float) and math.isnan(args[0])
        ),
        isInteger=Native(
            lambda this, args: (
                isinstance(_arg(args, 0), (int, float))
                and not isinstance(args[0], bool)
                and float(args[0]).is_integer()
            )
        ),
        isFinite=Native(
            lambda this, args: (
                isinstance(_arg(args, 0), (int, float)) and math.isfinite(args[0])
            )
        ),
        parseFloat=Native(_parse_float),
        parseInt=Native(_parse_int),
        MAX_SAFE_INTEGER=2**53 - 1,
        EPSILON=2.220446049250313e-16,
    )
    string = Native(
        lambda this, args: js_str(_arg(args, 0)) if args else "",
        "String",
        lambda args: js_str(_arg(args, 0)) if args else "",
    )
    string.props["fromCharCode"] = Native(
        lambda this, args: "".join(chr(int(to_number(a)) & 0xFFFF) for a in args)
    )
    symbol = Native(
        lambda this, args: Stub(("Symbol", js_str(_arg(args, 0)))), "Symbol"
    )
    symbol.props.update(
        iterator="@@iterator",
        toPrimitive="@@toPrimitive",
        asyncIterator="@@asyncIterator",
    )
    return {
        "Array": array,
        "Object": obj,
        "Math": math_obj,
        "Number": number,
        "String": string,
        "Boolean": Native(lambda this, args: truthy(_arg(args, 0)), "Boolean"),
        "Symbol": symbol,
        "Set": Native(lambda this, args: construct_set(args), "Set", construct_set),
        "Map": Native(lambda this, args: construct_map(args), "Map", construct_map),
        "WeakMap": Native(
            lambda this, args: construct_map([]), "WeakMap", construct_map
        ),
        "Promise": _promise_class(),
        "JSON": JSObject(parse=Native(_json_parse), stringify=Native(_json_stringify)),
        "parseInt": Native(_parse_int, "parseInt"),
        "parseFloat": Native(_parse_float, "parseFloat"),
        "isNaN": Native(
            lambda this, args: (
                math.isnan(to_number(_arg(args, 0)))
                if isinstance(to_number(_arg(args, 0)), float)
                else False
            ),
            "isNaN",
        ),
        "isFinite": Native(
            lambda this, args: math.isfinite(to_number(_arg(args, 0))), "isFinite"
        ),
        "Error": _error_class("Error"),
        "TypeError": _error_class("TypeError"),
        "RangeError": _error_class("RangeError"),
        "ReferenceError": _error_class("ReferenceError"),
        "SyntaxError": _error_class("SyntaxError"),
        "console": JSObject(
            log=Native(lambda this, args: UNDEFINED),
            warn=Native(lambda this, args: UNDEFINED),
            error=Native(lambda this, args: UNDEFINED),
            info=Native(lambda this, args: UNDEFINED),
            debug=Native(lambda this, args: UNDEFINED),
        ),
        "NaN": math.nan,
        "Infinity": math.inf,
        "encodeURIComponent": Native(
            lambda this, args: __import__("urllib.parse").parse.quote(
                js_str(_arg(args, 0)), safe="-_.!~*'()"
            )
        ),
        "decodeURIComponent": Native(
            lambda this, args: __import__("urllib.parse").parse.unquote(
                js_str(_arg(args, 0))
            )
        ),
    }


# Babel helpers as Python ------------------------------------------------------------


def _helper_class_call_check(rt: Interpreter) -> Native:
    return Native(lambda this, args: UNDEFINED, "classCallCheck")


def _helper_inherits(rt: Interpreter) -> Native:
    def run(this: Any, args: list[Any]) -> Any:
        sub, parent = _arg(args, 0), _arg(args, 1)
        if isinstance(sub, JSFunction):
            prototype = rt.prototype_of(sub)
            if isinstance(parent, (JSFunction, Native)):
                parent_proto = parent.props.get("prototype")
                if parent_proto is None and isinstance(parent, JSFunction):
                    parent_proto = rt.prototype_of(parent)
                prototype.proto = parent_proto
            sub.props["__super__"] = parent
        return UNDEFINED

    return Native(run, "inherits")


def _helper_create_super(rt: Interpreter) -> Native:
    def create(this: Any, args: list[Any]) -> Any:
        derived = _arg(args, 0)

        def construct_super(instance: Any, more: list[Any]) -> Any:
            parent = (
                derived.props.get("__super__")
                if isinstance(derived, JSFunction)
                else None
            )
            if (
                isinstance(parent, (JSFunction, Native))
                and parent is not rt.component_base
            ):
                result = rt.call(parent, instance, more)
                if _is_object(result) and not isinstance(result, Stub):
                    return result
            elif isinstance(instance, dict):  # React.Component
                instance["props"] = _arg(more, 0)
                instance.setdefault("state", UNDEFINED)
            return instance

        return Native(construct_super, "super")

    return Native(create, "createSuper")


def _helper_assert_this(rt: Interpreter) -> Native:
    return Native(lambda this, args: _arg(args, 0), "assertThisInitialized")


def _helper_to_array(rt: Interpreter) -> Native:
    return Native(
        lambda this, args: JSArray(iterate(_arg(args, 0))), "toConsumableArray"
    )


def _helper_sliced(rt: Interpreter) -> Native:
    def run(this: Any, args: list[Any]) -> Any:
        items = list(iterate(_arg(args, 0)))
        count = _arg(args, 1)
        if isinstance(count, (int, float)):
            items = items[: int(count)]
        return JSArray(items)

    return Native(run, "slicedToArray")


def _helper_object_spread(rt: Interpreter) -> Native:
    def run(this: Any, args: list[Any]) -> Any:
        target = _arg(args, 0)
        for source in args[1:]:
            if isinstance(source, dict) and isinstance(target, dict):
                target.update(source)
        return target

    return Native(run, "objectSpread")


def _helper_require(rt: Interpreter) -> Any:
    return Stub(("module",))


_HELPER_NATIVES: dict[str, Callable[[Interpreter], Any]] = {
    "webpack_require": _helper_require,
    "class_call_check": _helper_class_call_check,
    "inherits": _helper_inherits,
    "create_super": _helper_create_super,
    "assert_this": _helper_assert_this,
    "to_array": _helper_to_array,
    "sliced_to_array": _helper_sliced,
    "object_spread": _helper_object_spread,
}
