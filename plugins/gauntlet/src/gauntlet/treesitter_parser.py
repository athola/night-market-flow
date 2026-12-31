"""Tree-sitter AST extraction for multi-language code graphs."""

from __future__ import annotations

import hashlib
import logging
import re
from pathlib import Path
from typing import Any, NamedTuple

from gauntlet.models import EdgeKind, GraphEdge, GraphNode, NodeKind

# The parser is built here because language-pack 2.x has no ``get_parser``,
# while ``get_language`` exists in every release the declared range allows.
try:
    from tree_sitter import Parser
    from tree_sitter_language_pack import get_language
except ImportError:  # pragma: no cover
    get_language = None  # type: ignore[assignment]  # sentinel for missing optional dep

# ---------------------------------------------------------------------------
# Extension -> language mapping
# ---------------------------------------------------------------------------

_EXT_TO_LANG: dict[str, str] = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".go": "go",
    ".rs": "rust",
    ".java": "java",
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".hpp": "cpp",
    ".cs": "csharp",
    ".rb": "ruby",
    ".php": "php",
    ".kt": "kotlin",
    ".swift": "swift",
    ".scala": "scala",
    ".lua": "lua",
    ".r": "r",
    ".R": "r",
}

_JS_FUNCTIONS = {
    "function_declaration",
    "method_definition",
    "arrow_function",
    "function_expression",
}
_TS_CLASSES = {
    "class_declaration",
    "abstract_class_declaration",
    "interface_declaration",
}

# AST node types per language for structural detection
_CLASS_TYPES: dict[str, set[str]] = {
    "python": {"class_definition"},
    "javascript": {"class_declaration"},
    "typescript": _TS_CLASSES,
    "tsx": _TS_CLASSES,
    "go": {"type_declaration"},
    "rust": {"struct_item", "enum_item", "trait_item", "impl_item"},
    "java": {
        "class_declaration",
        "interface_declaration",
        "enum_declaration",
        "record_declaration",
    },
    "csharp": {
        "class_declaration",
        "interface_declaration",
        "struct_declaration",
        "record_declaration",
        "enum_declaration",
    },
    "ruby": {"class", "module"},
    "php": {
        "class_declaration",
        "interface_declaration",
        "trait_declaration",
        "enum_declaration",
    },
    "kotlin": {"class_declaration", "object_declaration"},
    "swift": {"class_declaration", "protocol_declaration"},
    "scala": {"class_definition", "object_definition", "trait_definition"},
    "c": {"struct_specifier"},
    "cpp": {"class_specifier", "struct_specifier"},
}

_FUNCTION_TYPES: dict[str, set[str]] = {
    "python": {"function_definition"},
    "javascript": _JS_FUNCTIONS,
    "typescript": _JS_FUNCTIONS,
    "tsx": _JS_FUNCTIONS,
    "go": {"function_declaration", "method_declaration"},
    "rust": {"function_item"},
    "java": {"method_declaration", "constructor_declaration"},
    "csharp": {
        "method_declaration",
        "constructor_declaration",
        "local_function_statement",
    },
    "ruby": {"method", "singleton_method"},
    "php": {"function_definition", "method_declaration"},
    "kotlin": {"function_declaration"},
    "swift": {"function_declaration", "init_declaration"},
    "scala": {"function_definition"},
    "c": {"function_definition"},
    "cpp": {"function_definition"},
    "lua": {"function_declaration", "function_definition"},
    "r": {"function_definition"},
}

_IMPORT_TYPES: dict[str, set[str]] = {
    "python": {"import_statement", "import_from_statement"},
    "javascript": {"import_statement"},
    "typescript": {"import_statement"},
    "tsx": {"import_statement"},
    "go": {"import_spec"},
    "rust": {"use_declaration"},
    "java": {"import_declaration"},
    "csharp": {"using_directive"},
    "ruby": {"call"},  # an import only when it calls a name in _IMPORT_CALLS
    "php": {"namespace_use_declaration"},
    "kotlin": {"import_header"},
    "swift": {"import_declaration"},
    "scala": {"import_declaration"},
    "c": {"preproc_include"},
    "cpp": {"preproc_include"},
    "lua": {"function_call"},
    "r": {"call"},
}

# Languages that import by calling a function.
_IMPORT_CALLS: dict[str, set[str]] = {
    "ruby": {"require", "require_relative", "load"},
    "lua": {"require"},
    "r": {"library", "require", "requireNamespace", "source"},
}

_TEST_PREFIXES = ("test_", "Test", "test", "spec_")


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def detect_language(file_path: str) -> str | None:
    """Detect programming language from file extension."""
    ext = Path(file_path).suffix
    return _EXT_TO_LANG.get(ext)


class FileContext(NamedTuple):
    """Invariant file context threaded unchanged through AST recursion."""

    file_path: str
    language: str
    file_hash: str


def parser_available() -> bool:
    """Whether tree-sitter can be loaded in this interpreter.

    ``parse_file`` returns empty lists without it, which a caller cannot
    tell apart from a file with nothing to extract.
    """
    return get_language is not None


def parse_file(file_path: str) -> tuple[list[GraphNode], list[GraphEdge]]:
    """Parse a source file and extract nodes and edges.

    Returns empty lists for unsupported languages or parse errors.
    """
    language = detect_language(file_path)
    if not language or get_language is None:
        return [], []

    path = Path(file_path)
    if not path.exists():
        return [], []

    try:
        source = path.read_bytes()
        file_hash = hashlib.sha256(source).hexdigest()
    except OSError:
        return [], []

    try:
        parser = Parser(get_language(language))  # type: ignore[arg-type]  # str from detect_language
        tree = parser.parse(source)
    except Exception as exc:  # noqa: BLE001 - catch-all for parse errors in unknown grammars
        logging.getLogger(__name__).debug(
            "tree-sitter parse failed for %s: %s: %s",
            file_path,
            type(exc).__name__,
            exc,
        )
        return [], []

    nodes: list[GraphNode] = []
    edges: list[GraphEdge] = []

    # Always create a File node
    file_node = GraphNode(
        kind=NodeKind.FILE,
        qualified_name=file_path,
        file_path=file_path,
        line_start=0,
        line_end=tree.root_node.end_point[0],
        language=language,
        file_hash=file_hash,
    )
    nodes.append(file_node)

    _extract_from_tree(
        tree.root_node,
        FileContext(file_path, language, file_hash),
        nodes,
        edges,
        parent_name="",
    )

    return nodes, edges


# ---------------------------------------------------------------------------
# Recursive AST walker
# ---------------------------------------------------------------------------


def _extract_from_tree(
    node: Any,
    fctx: FileContext,
    nodes: list[GraphNode],
    edges: list[GraphEdge],
    parent_name: str,
) -> None:
    """Walk the AST and extract structural nodes and relationship edges."""
    file_path, language, file_hash = fctx
    class_types = _CLASS_TYPES.get(language, set())
    func_types = _FUNCTION_TYPES.get(language, set())
    import_types = _IMPORT_TYPES.get(language, set())

    node_type = node.type

    if node_type in class_types:
        cls_name = _definition_name(node, language)
        if cls_name:
            if parent_name:
                cls_name = f"{parent_name}.{cls_name}"
            qn = f"{file_path}::{cls_name}"
            graph_node = GraphNode(
                kind=NodeKind.CLASS,
                qualified_name=qn,
                file_path=file_path,
                line_start=node.start_point[0],
                line_end=node.end_point[0],
                language=language,
                parent_name=parent_name,
                file_hash=file_hash,
            )
            nodes.append(graph_node)

            # CONTAINS edge from file to class
            edges.append(
                GraphEdge(
                    kind=EdgeKind.CONTAINS,
                    source_qn=file_path,
                    target_qn=qn,
                    file_path=file_path,
                    line=node.start_point[0],
                )
            )

            # Extract inheritance
            _extract_inheritance(node, file_path, qn, edges)

            # Recurse with class as parent
            for child in node.children:
                _extract_from_tree(
                    child,
                    fctx,
                    nodes,
                    edges,
                    parent_name=cls_name,
                )
            return

    if node_type in func_types:
        func_name = _definition_name(node, language)
        if func_name:
            is_test = _is_test_function(func_name)
            parent_name = _method_owner(node, language, parent_name)
            if parent_name:
                qn = f"{file_path}::{parent_name}.{func_name}"
            else:
                qn = f"{file_path}::{func_name}"

            graph_node = GraphNode(
                kind=NodeKind.TEST if is_test else NodeKind.FUNCTION,
                qualified_name=qn,
                file_path=file_path,
                line_start=node.start_point[0],
                line_end=node.end_point[0],
                language=language,
                parent_name=parent_name,
                is_test=is_test,
                file_hash=file_hash,
            )
            nodes.append(graph_node)

            # CONTAINS edge from parent
            if parent_name:
                parent_qn = f"{file_path}::{parent_name}"
                edges.append(
                    GraphEdge(
                        kind=EdgeKind.CONTAINS,
                        source_qn=parent_qn,
                        target_qn=qn,
                        file_path=file_path,
                        line=node.start_point[0],
                    )
                )

            # Extract calls from function body, stopping at any nested
            # definition. Those are visited below in their own right.
            _extract_calls(node, file_path, language, qn, edges)

            # Recurse with this function as parent, mirroring the class
            # branch above. Closures and local helpers are ordinary
            # Python, and a graph without them attributes their calls to
            # whatever encloses them.
            nested_parent = f"{parent_name}.{func_name}" if parent_name else func_name
            for child in node.children:
                _extract_from_tree(
                    child,
                    fctx,
                    nodes,
                    edges,
                    parent_name=nested_parent,
                )
            return

    if node_type in import_types:
        _extract_import(node, file_path, language, edges)

    # Recurse into children
    for child in node.children:
        _extract_from_tree(
            child,
            fctx,
            nodes,
            edges,
            parent_name=parent_name,
        )


# ---------------------------------------------------------------------------
# Name extraction
# ---------------------------------------------------------------------------


def _node_text(node: Any) -> str:
    """Decode a tree-sitter node's source text."""
    text = node.text
    return text.decode("utf-8") if isinstance(text, bytes) else text


def _name_like(text: str) -> str:
    """Last component of a dotted, scoped or generic name."""
    return re.split(r"::|\\|\.", text.split("<", 1)[0])[-1].strip()


def _definition_name(node: Any, language: str) -> str:
    """Name a class or function definition, or "" when it has none.

    An anonymous function takes the name it is assigned to. One that is
    never assigned, such as a callback, stays unnamed, and its calls belong
    to the function around it.
    """
    if language in ("c", "cpp"):
        return _c_definition_name(node)
    if node.type in ("arrow_function", "function_expression") or (
        node.type == "function_definition" and language in ("lua", "r")
    ):
        return _assigned_name(node, language)
    if node.type == "impl_item":
        # ``impl T for A`` defines methods of A. T comes first in the tree.
        implemented = node.child_by_field_name("type")
        return _name_like(_node_text(implemented)) if implemented else ""
    name = "init" if node.type == "init_declaration" else _extract_name(node)
    if language == "ruby":
        name = _name_like(name)
    return _dotted(name, language) if language == "lua" else name


def _c_definition_name(node: Any) -> str:
    """Name a C or C++ definition."""
    if node.type == "function_definition":
        return _declarator_name(node.child_by_field_name("declarator"))
    # A struct without a body is a forward declaration or a mention, as in
    # ``struct Q *q``.
    if node.child_by_field_name("body") is None:
        return ""
    return _name_like(_extract_name(node))


def _declarator_name(node: Any) -> str:
    """Name a C or C++ function from its declarator.

    The name is wrapped once per pointer, reference and parameter list.
    A qualified name keeps only its class, as ``A.out``, because the class
    itself is recorded without its namespace.
    """
    while node is not None:
        if node.type == "qualified_identifier":
            inner = _declarator_name(node.child_by_field_name("name"))
            scope = node.child_by_field_name("scope")
            if not inner or "." in inner or scope is None:
                return inner
            return f"{_name_like(_node_text(scope))}.{inner}"
        if node.type == "operator_cast":
            return _node_text(node).split("(", 1)[0].strip()
        if node.type in (
            "identifier",
            "field_identifier",
            "type_identifier",
            "destructor_name",
            "operator_name",
        ):
            return _node_text(node)
        wrapped = node.child_by_field_name("declarator")
        if wrapped is None:
            wrapped = next(
                (c for c in node.named_children if c.type.endswith("declarator")), None
            )
        node = wrapped
    return ""


# Where the assigned name is, for each JS/TS form that names a function.
_ASSIGNMENT_FIELDS = {
    "variable_declarator": "name",
    "public_field_definition": "name",  # TS
    "field_definition": "property",  # JS
    "assignment_expression": "left",
}


def _assigned_name(node: Any, language: str) -> str:
    """Name an anonymous function by the variable or field it is assigned to."""
    parent = node.parent
    if parent is None:
        return ""
    if language == "r":
        return _r_assigned_name(parent)
    if language == "lua":
        return _lua_assigned_name(node, parent)
    field = _ASSIGNMENT_FIELDS.get(parent.type)
    target = parent.child_by_field_name(field) if field else None
    if target is None or not target.type.endswith(("identifier", "member_expression")):
        return ""  # a callback, a destructuring pattern or a computed key
    return _node_text(target).rsplit(".", 1)[-1]


def _r_assigned_name(parent: Any) -> str:
    """Name from ``f <- function() ...``."""
    if parent.type != "binary_operator":
        return ""
    if parent.children[1].type not in ("<-", "<<-", "="):
        return ""
    target = parent.child_by_field_name("lhs")
    if target is None or target.type not in ("identifier", "string"):
        return ""
    return _node_text(target).strip("\"'`")


def _lua_assigned_name(node: Any, parent: Any) -> str:
    """Name from ``a, b = function() ... end, 1``, matched by position."""
    if parent.type != "expression_list" or parent.parent is None:
        return ""
    if parent.parent.type != "assignment_statement":
        return ""
    targets = parent.parent.named_children[0].named_children
    index = parent.named_children.index(node)
    return _dotted(_node_text(targets[index]), "lua") if index < len(targets) else ""


def _method_owner(node: Any, language: str, enclosing: str) -> str:
    """Return the scope a function belongs to.

    Go declares a method outside its type and names the type in the
    receiver. Every other language nests it in *enclosing*.
    """
    if language != "go" or node.type != "method_declaration":
        return enclosing
    pending = [node.child_by_field_name("receiver")]
    while pending:
        current = pending.pop(0)
        if current is None:
            continue
        if current.type == "type_identifier":
            return _node_text(current)
        pending.extend(current.children)
    return enclosing


def _extract_name(node: Any) -> str:
    """Extract the identifier name from a class/function definition node.

    The grammar's own ``name`` field is consulted first, because scanning
    direct children for an identifier type picks up whatever identifier
    comes first, which is not always the name. In Go a
    ``method_declaration`` holds its receiver, its ``field_identifier``
    name and its return type as siblings, so the old scan returned the
    return type: ``func (g *Greeter) Greet() string`` was recorded as a
    function named ``string``.

    ``type_declaration`` has no name of its own. It wraps one or more
    ``type_spec`` children that carry the ``type_identifier``, so a scan
    of direct children found nothing and every Go struct was dropped.
    """
    named = node.child_by_field_name("name")
    if named is not None:
        return _node_text(named)

    # Go wraps its type names one level down.
    for child in node.children:
        if child.type in ("type_spec", "type_alias"):
            spec_name = child.child_by_field_name("name")
            if spec_name is not None:
                return _node_text(spec_name)
            for grandchild in child.children:
                if grandchild.type in ("type_identifier", "identifier"):
                    return _node_text(grandchild)

    for child in node.children:
        if child.type in (
            "identifier",
            "name",
            "type_identifier",
            "field_identifier",
            "simple_identifier",  # Kotlin
        ):
            return _node_text(child)
    return ""


# ---------------------------------------------------------------------------
# Relationship extraction
# ---------------------------------------------------------------------------


_BASE_TYPES = {
    "argument_list",  # Python: class Foo(Bar)
    "superclass",  # Ruby, Java
    "super_interfaces",  # Java
    "extends_interfaces",  # Java interfaces
    "class_heritage",  # JS/TS
    "extends_type_clause",  # TS interfaces
    "base_class_clause",  # C++
    "base_list",  # C#
    "base_clause",  # PHP
    "class_interface_clause",  # PHP
    "delegation_specifier",  # Kotlin
    "inheritance_specifier",  # Swift
    "extends_clause",  # Scala
}


def _extract_inheritance(
    node: Any,
    file_path: str,
    class_qn: str,
    edges: list[GraphEdge],
) -> None:
    """Extract INHERITS edges from class definition."""
    for child in node.children:
        if child.type in _BASE_TYPES:
            for ident in _find_identifiers(child):
                edges.append(
                    GraphEdge(
                        kind=EdgeKind.INHERITS,
                        source_qn=class_qn,
                        target_qn=ident,
                        file_path=file_path,
                        line=child.start_point[0],
                    )
                )


def _extract_calls(
    node: Any,
    file_path: str,
    language: str,
    caller_qn: str,
    edges: list[GraphEdge],
) -> None:
    """Extract CALLS edges from function call expressions.

    Stops at a named function or class nested inside. A call written
    inside a local helper belongs to the helper, and `_extract_from_tree`
    visits that helper separately. Walking through the boundary would
    record the call once per enclosing scope and inflate the caller's
    blast radius.
    """
    nested_types = _FUNCTION_TYPES.get(language, set()) | _CLASS_TYPES.get(
        language, set()
    )

    if node.type in _CALL_TYPES:
        callee_name = _extract_callee_name(node, language)
        if callee_name:
            edges.append(
                GraphEdge(
                    kind=EdgeKind.CALLS,
                    source_qn=caller_qn,
                    target_qn=callee_name,
                    file_path=file_path,
                    line=node.start_point[0],
                )
            )

    for child in node.children:
        if child.type in nested_types and _definition_name(child, language):
            continue
        _extract_calls(child, file_path, language, caller_qn, edges)


_CALL_TYPES = {
    "call",  # Python, Ruby, R
    "call_expression",  # JS/TS, Go, Rust, C/C++, Kotlin, Swift, Scala
    "new_expression",  # JS/TS, C++
    "method_invocation",  # Java
    "object_creation_expression",  # Java, C#, PHP
    "invocation_expression",  # C#
    "function_call_expression",  # PHP
    "member_call_expression",  # PHP
    "nullsafe_member_call_expression",  # PHP
    "scoped_call_expression",  # PHP
    "instance_expression",  # Scala
    "function_call",  # Lua
}

# Node types that name a callee. Anything else in that position, such as a
# function literal called in place, has no name to record.
_CALLEE_TYPES = {
    "identifier",
    "field_identifier",
    "simple_identifier",
    "type_identifier",
    "constant",
    "name",
    "qualified_name",
    "attribute",
    "member_expression",
    "selector_expression",
    "field_expression",
    "qualified_identifier",
    "scoped_identifier",
    "scoped_type_identifier",
    "member_access_expression",
    "conditional_access_expression",
    "navigation_expression",
    "dot_index_expression",
    "method_index_expression",
    "namespace_operator",
    "extract_operator",
}

# A callee with type arguments wraps the name: ``f<int>``, ``f[Int]``.
_GENERIC_TYPES = {
    "generic_function",
    "generic_name",
    "generic_type",
    "template_function",
    "template_type",
}

# How each language spells the step from a receiver to its member. The
# graph splits a callee on ``.`` alone.
_SEPARATORS = {
    "c": re.compile(r"->"),
    "cpp": re.compile(r"->|::"),
    "rust": re.compile(r"::"),
    "php": re.compile(r"\?->|->|::|\\"),
    "ruby": re.compile(r"&\.|::"),
    "java": re.compile(r"::"),
    "csharp": re.compile(r"\?\.|::"),
    "kotlin": re.compile(r"\?\.|!!\.|::"),
    "swift": re.compile(r"[?!]\."),
    "lua": re.compile(r":"),
    "r": re.compile(r":::?|[$@]"),
}

# Edges cut a long target at its end, which is where the method name is.
_MAX_RECEIVER_LEN = 200


def _dotted(text: str, language: str) -> str:
    """Spell a callee with ``.`` between its parts and no type arguments."""
    separators = _SEPARATORS.get(language)
    if separators is None:
        return text
    text = "".join(text.split())
    if language == "php":
        text = text.replace("$", "")
    if language != "r":  # R has no type arguments, and ``<-`` is assignment
        text = re.sub(r"(?:::)?<[\w:.,*&?\[\]]*>", "", text)
    text = separators.sub(".", text).strip(".")
    receiver, dot, name = text.rpartition(".")
    return f"{receiver[-_MAX_RECEIVER_LEN:]}{dot}{name}"


def _extract_callee_name(node: Any, language: str) -> str:
    """Name what a call expression calls, with its receiver when it has one."""
    receiver = None
    for field in ("object", "scope", "receiver"):
        receiver = receiver or node.child_by_field_name(field)
    callee = None
    for field in ("function", "method", "constructor", "name", "type"):
        callee = callee or node.child_by_field_name(field)
    if callee is None:
        # Kotlin, Swift, and constructor calls in PHP and Scala.
        callee = node.named_children[0] if node.named_children else None
    if callee is not None and callee.type in _GENERIC_TYPES:
        callee = callee.named_children[0]
    if callee is None:
        return ""
    if callee.type == "member_binding_expression":
        # C# ``x?.H()``: the receiver is on the expression around the call.
        receiver = node.parent.child_by_field_name("condition")
        callee = callee.child_by_field_name("name")
    if callee is None or callee.type not in _CALLEE_TYPES:
        return ""
    text = _node_text(callee)
    if receiver is not None:
        text = f"{_node_text(receiver)}.{text}"
    return _dotted(text, language)


def _import_targets(node: Any, language: str) -> list[str]:
    """Name each module an import statement brings in, as written."""
    if language in _IMPORT_CALLS:
        return _imported_by_call(node, language)
    if language == "php":
        return _php_imports(node)
    if language == "scala":
        path = node.children_by_field_name("path")
        return [".".join(_node_text(part) for part in path if part.type != ".")]
    if node.type == "import_statement" and language == "python":
        names = node.children_by_field_name("name")
        return [_node_text(name.child_by_field_name("name") or name) for name in names]
    target = _imported_module(node)
    return [_node_text(target).strip("\"'`<>")] if target is not None else []


def _imported_module(node: Any) -> Any:
    """Node that names the module, for a statement that imports just one."""
    for field in ("module_name", "source", "path"):  # Python, JS/TS, then Go and C
        target = node.child_by_field_name(field)
        if target is not None:
            return target
    used = node.child_by_field_name("argument")  # Rust
    if used is not None:
        path = used.child_by_field_name("path")
        if used.type in ("use_as_clause", "scoped_use_list") and path is not None:
            return path
        is_glob = used.type == "use_wildcard" and used.named_children
        return used.named_children[0] if is_glob else used
    named = [
        child
        for child in node.named_children
        if child.type in ("identifier", "scoped_identifier", "qualified_name")
    ]
    # C# puts an alias first: ``using X = A.B``.
    return named[-1] if named else None


def _imported_by_call(node: Any, language: str) -> list[str]:
    """Return the module ``require 'x'`` or a relative names, if this is one."""
    if _extract_callee_name(node, language) not in _IMPORT_CALLS[language]:
        return []
    arguments = node.child_by_field_name("arguments")
    if arguments is None or not arguments.named_children:
        return []
    target = arguments.named_children[0]
    if target.type == "argument":  # R
        target = target.child_by_field_name("value")
    # Only R quotes a bare name. Elsewhere a name is a variable.
    if target is None or not (
        target.type == "string" or (language == "r" and target.type == "identifier")
    ):
        return []
    return [_node_text(target).strip("\"'")]


def _php_imports(node: Any) -> list[str]:
    """Name each class a ``use`` statement imports, group form included."""
    prefix = ""
    clauses = []
    for child in node.named_children:
        if child.type == "namespace_name":
            prefix = _node_text(child) + "\\"
        elif child.type == "namespace_use_group":
            clauses += child.named_children
        else:
            clauses.append(child)
    return [
        prefix + _node_text(clause.named_children[0])
        for clause in clauses
        if clause.type == "namespace_use_clause"
    ]


def _extract_import(
    node: Any,
    file_path: str,
    language: str,
    edges: list[GraphEdge],
) -> None:
    """Extract IMPORTS_FROM edges from import statements."""
    for target in _import_targets(node, language):
        if target:
            edges.append(
                GraphEdge(
                    kind=EdgeKind.IMPORTS_FROM,
                    source_qn=file_path,
                    target_qn=target,
                    file_path=file_path,
                    line=node.start_point[0],
                )
            )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _find_identifiers(node: Any) -> list[str]:
    """Recursively find all identifier text in a subtree.

    Error recovery inserts an empty identifier where one is missing, as in
    ``class A extends {``. An edge cannot name it, so it is left out.
    """
    results: list[str] = []
    if node.type in ("identifier", "type_identifier", "constant", "name"):
        text = _node_text(node)
        if text:
            results.append(text)
    for child in node.children:
        results.extend(_find_identifiers(child))
    return results


def _is_test_function(name: str) -> bool:
    """Check if a function name indicates a test."""
    return any(name.startswith(prefix) for prefix in _TEST_PREFIXES)
