"""Every mapped language yields its definitions, calls, imports and bases.

The parser grew up on Python, JavaScript and Go, and the other languages
were mapped without a test. Each came back partly empty: C and C++ had no
functions, Java and PHP no calls, and Ruby filed every call as an import.
A graph with a missing half reads as a small blast radius.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from gauntlet.graph import GraphStore
from gauntlet.models import EdgeKind, NodeKind, Resolution
from gauntlet.treesitter_parser import _EXT_TO_LANG, parse_file

# name -> (source, definitions, calls as caller>callee, imports, bases)
CASES: dict[str, tuple[str, set[str], set[str], set[str], set[str]]] = {
    "a.py": (
        "import a, b.c\nimport numpy as np\nfrom .m import q\n"
        "class A(B):\n    def m(self):\n        self.k()\n        np.z()\n",
        {"A", "A.m"},
        {"A.m>self.k", "A.m>np.z"},
        {"a", "b.c", "numpy", ".m"},
        {"A>B"},
    ),
    "a.js": (
        "import d from './x.js';\nconst h = () => g();\n"
        "const k = function () { h(); };\nexports.e = () => 1;\n"
        "function f(xs) { xs.map(x => g(x)); }\n"
        "class A extends B { p = () => q(); m() { new C(); } }\n",
        {"h", "k", "e", "f", "A", "A.p", "A.m"},
        {"h>g", "k>h", "f>xs.map", "f>g", "A.p>q", "A.m>C"},
        {"./x.js"},
        {"A>B"},
    ),
    "a.ts": (
        "interface I {}\nabstract class Z {}\n"
        "class A extends B { p = () => q(); m(): void { f<number>(1); } }\n",
        {"I", "Z", "A", "A.p", "A.m"},
        {"A.p>q", "A.m>f"},
        set(),
        {"A>B"},
    ),
    "a.tsx": (
        "function f() { return <div>{g()}</div>; }\n",
        {"f"},
        {"f>g"},
        set(),
        set(),
    ),
    "a.go": (
        'package m\nimport (\n"fmt"\nz "a/b"\n)\nimport "os"\n'
        "type A struct{}\nfunc f() { fmt.Println(1); go func() { g() }() }\n",
        {"A", "f"},
        {"f>fmt.Println", "f>g"},
        {"fmt", "a/b", "os"},
        set(),
    ),
    "a.rs": (
        "use std::fs;\nuse a::{b, c};\nuse d as e;\nuse w::*;\n"
        "struct A;\ntrait T { fn d(&self) {} }\n"
        "impl T for A { fn m(&self) { fs::read(1); self.k(); v::<i32>(); } }\n"
        "impl<X> T for F<X> { fn n() {} }\n",
        {"A", "T", "T.d", "A.m", "F", "F.n"},
        {"A.m>fs.read", "A.m>self.k", "A.m>v"},
        {"std::fs", "a", "d", "w"},
        set(),
    ),
    "a.java": (
        "import java.util.List;\nenum E { X }\n"
        "class A extends B implements I {\n"
        "  void m() { g(); x.h(); new C(); new L<X>(); this.k(); a().b(); }\n}\n",
        {"E", "A", "A.m"},
        {"A.m>g", "A.m>x.h", "A.m>C", "A.m>L", "A.m>this.k", "A.m>a", "A.m>a().b"},
        {"java.util.List"},
        {"A>B", "A>I"},
    ),
    "a.c": (
        '#include <stdio.h>\n#include "a.h"\nstruct S { int x; };\n'
        "static int *f(struct Q *q) { g(); q->h(); return 0; }\n"
        "int (*fp(void))(int) { return 0; }\n",
        {"S", "f", "fp"},
        {"f>g", "f>q.h"},
        {"stdio.h", "a.h"},
        set(),
    ),
    "a.cpp": (
        "#include <x>\nstruct Fwd;\nclass A : public B, private N::C {\n"
        "  void m() { g(); this->h(); N::k(); a.b<int>(); new D(); }\n"
        "  ~A() {}\n  bool operator==(int o) { return true; }\n};\n"
        "void A::out() { v<int>(); }\n"
        "template<class T> void P<T>::t() {}\n"
        "bool N::A::operator<(int x) { return 1; }\n"
        "A::operator bool() { return 1; }\nint& r() { return x; }\n",
        {
            "A",
            "A.m",
            "A.~A",
            "A.operator==",
            "A.out",
            "P.t",
            "A.operator<",
            "A.operator bool",
            "r",
        },
        {"A.m>g", "A.m>this.h", "A.m>N.k", "A.m>a.b", "A.m>D", "A.out>v"},
        {"x"},
        {"A>B", "A>C"},
    ),
    "a.cs": (
        "using System;\nusing A.B;\nstruct S {}\nrecord R(int x);\nenum E { X }\n"
        "class A : B, I { void M() { G(); x.H(); y?.Q(); F<int>(); new C(); } }\n",
        {"S", "R", "E", "A", "A.M"},
        {"A.M>G", "A.M>x.H", "A.M>y.Q", "A.M>F", "A.M>C"},
        {"System", "A.B"},
        {"A>B", "A>I"},
    ),
    "a.rb": (
        "require 'x'\nrequire_relative 'y'\nclass A < B\n  def m\n    g()\n"
        "    x&.h\n    puts 'a'\n  end\n  def self.s\n    h()\n  end\nend\n",
        {"A", "A.m", "A.s"},
        {"A.m>g", "A.m>x.h", "A.m>puts", "A.s>h"},
        {"x", "y"},
        {"A>B"},
    ),
    "a.php": (
        "<?php\nuse X\\Y;\nuse P\\{Q, R};\nuse D as E;\ntrait T {}\n"
        "class A extends B implements I {\n"
        "  function m() { g(); $this->h(); $x?->n(); C::s(); new D(); \\V\\k(); }\n}\n",
        {"T", "A", "A.m"},
        {"A.m>g", "A.m>this.h", "A.m>x.n", "A.m>C.s", "A.m>D", "A.m>V.k"},
        {"X\\Y", "P\\Q", "P\\R", "D"},
        {"A>B", "A>I"},
    ),
    "a.kt": (
        "import x.y\nclass A : B(), I { fun m() { g(); x?.h(); this.k(); C<Int>() } }\n"
        "object O {}\nfun f() { xs.map { g(it) } }\nfun String.ext() {}\n",
        {"A", "A.m", "O", "f", "ext"},
        {"A.m>g", "A.m>x.h", "A.m>this.k", "A.m>C", "f>xs.map", "f>g"},
        {"x.y"},
        {"A>B", "A>I"},
    ),
    "a.swift": (
        "import X\nprotocol P {}\nclass A: B {\n  init() {\n    g()\n  }\n"
        "  func m() {\n    x?.h()\n    self.k()\n  }\n}\n",
        {"P", "A", "A.init", "A.m"},
        {"A.init>g", "A.m>x.h", "A.m>self.k"},
        {"X"},
        {"A>B"},
    ),
    "a.scala": (
        "import x.y\ntrait T {}\nclass A extends B with C {\n"
        "  def m() = { g(); x.h(); new D(); f[Int](1) }\n}\n",
        {"T", "A", "A.m"},
        {"A.m>g", "A.m>x.h", "A.m>D", "A.m>f"},
        {"x.y"},
        {"A>B", "A>C"},
    ),
    "a.lua": (
        "local x = require('m')\nfunction f() g() end\nlocal function l() x.h() end\n"
        "function M.s() x:w() end\nfunction M:t() end\nlocal k = function() g() end\n"
        "M.z = function() end\n",
        {"f", "l", "M.s", "M.t", "k", "M.z"},
        {"f>g", "l>x.h", "M.s>x.w", "k>g"},
        {"m"},
        set(),
    ),
    "a.R": (
        "library(dplyr)\nsource('b.R')\nf <- function(a) g(a)\n"
        "h = function() { p::q(); x$y(); sapply(z, function(i) w(i)) }\n",
        {"f", "h"},
        {"f>g", "h>p.q", "h>x.y", "h>sapply", "h>w"},
        {"dplyr", "b.R"},
        set(),
    ),
}


def _symbol(qualified_name: str) -> str:
    return qualified_name.split("::", 1)[-1]


def test_every_mapped_language_has_a_case() -> None:
    """A language added to the map needs a row above."""
    covered = {_EXT_TO_LANG[Path(name).suffix] for name in CASES}
    assert covered == set(_EXT_TO_LANG.values())


@pytest.mark.parametrize("name", list(CASES))
def test_extracts_the_whole_file(tmp_path: Path, name: str) -> None:
    source, definitions, calls, imports, bases = CASES[name]
    path = tmp_path / name
    path.write_text(source)
    nodes, edges = parse_file(str(path))

    def pairs(kind: EdgeKind) -> set[str]:
        return {
            f"{_symbol(e.source_qn)}>{_symbol(e.target_qn)}"
            for e in edges
            if e.kind == kind
        }

    assert {
        _symbol(n.qualified_name) for n in nodes if n.kind != NodeKind.FILE
    } == definitions
    assert pairs(EdgeKind.CALLS) == calls
    assert {e.target_qn for e in edges if e.kind == EdgeKind.IMPORTS_FROM} == imports
    assert pairs(EdgeKind.INHERITS) == bases


def test_a_long_receiver_keeps_the_method_name(tmp_path: Path) -> None:
    """Names are cut at a maximum length, and the method is at the end."""
    chain = "b" + ".with(x)" * 400
    path = tmp_path / "Long.java"
    path.write_text(f"class A {{ void m() {{ {chain}.done(); }} }}\n")
    _, edges = parse_file(str(path))
    assert any(e.target_qn.endswith(".done") for e in edges if e.kind == EdgeKind.CALLS)


def test_a_missing_base_name_does_not_stop_the_build(tmp_path: Path) -> None:
    """A half-typed class yields an empty identifier, which no edge accepts."""
    path = tmp_path / "a.cpp"
    path.write_text("class A : public { void m() { g(); } };\n")
    nodes, _ = parse_file(str(path))
    assert nodes


def _resolved(tmp_path: Path, files: dict[str, str]) -> dict[str, tuple[str, str]]:
    """Build a graph and map caller to (callee, resolution)."""
    store = GraphStore(str(tmp_path / "graph.db"))
    callers = []
    try:
        for name, source in files.items():
            path = tmp_path / name
            path.write_text(source)
            nodes, edges = parse_file(str(path))
            store.store_file(str(path), nodes, edges)
            callers += [n.qualified_name for n in nodes]
        store.resolve_call_targets()
        return {
            _symbol(e.source_qn): (_symbol(e.target_qn), str(e.resolution))
            for qn in callers
            for e in store.get_edges_by_source(qn)
            if e.kind == EdgeKind.CALLS
        }
    finally:
        store.close()


@pytest.mark.parametrize(
    ("name", "source"),
    [
        ("A.java", "class A { void m() { g(); } void g() {} }\n"),
        ("a.cs", "class A { void m() { g(); } void g() {} }\n"),
        ("a.cpp", "class A { void m() { g(); } void g() {} };\n"),
        ("a.kt", "class A { fun m() { g() }\n fun g() {} }\n"),
        ("a.swift", "class A {\n func m() { g() }\n func g() {}\n}\n"),
        ("a.scala", "class A { def m() = { g() }\n def g() = {} }\n"),
        ("a.rb", "class A\n def m\n  g()\n end\n def g\n end\nend\n"),
    ],
)
def test_a_bare_call_reaches_the_callers_own_method(
    tmp_path: Path, name: str, source: str
) -> None:
    """These languages let a method call a sibling with no receiver."""
    # A same-named method on an unrelated class must not make it ambiguous.
    other = source.replace("class A", "class Z").replace("m()", "n()")
    other = other.replace("def m\n", "def n\n")
    found = _resolved(tmp_path, {name: source, f"other{Path(name).suffix}": other})
    assert found["A.m"] == ("A.g", str(Resolution.EXACT))


def test_a_python_bare_call_still_never_reaches_a_method(tmp_path: Path) -> None:
    source = "class A:\n    def m(self):\n        g()\n    def g(self):\n        pass\n"
    assert _resolved(tmp_path, {"a.py": source})["A.m"][0] == "g"


@pytest.mark.parametrize(
    ("name", "source"),
    [
        ("a.php", "<?php class A { function m() { $this->g(); } function g() {} }\n"),
        ("a.ts", "class A { m() { this.g(); } g() {} }\n"),
        ("A.java", "class A { void m() { this.g(); } void g() {} }\n"),
    ],
)
def test_this_reaches_the_callers_own_method(
    tmp_path: Path, name: str, source: str
) -> None:
    other = source.replace("class A", "class Z").replace("m()", "n()")
    found = _resolved(tmp_path, {name: source, f"other{Path(name).suffix}": other})
    assert found["A.m"] == ("A.g", str(Resolution.EXACT))


def test_an_out_of_line_cpp_method_is_a_method(tmp_path: Path) -> None:
    """``void A::g() {}`` in a source file, with the class in a header."""
    source = "void A::g() {}\nvoid A::m() { g(); }\nvoid f(A a) { a.g(); }\n"
    found = _resolved(tmp_path, {"a.cpp": source})
    assert found["A.m"] == ("A.g", str(Resolution.EXACT))
    assert found["f"] == ("A.g", str(Resolution.NAME_GUESS))
