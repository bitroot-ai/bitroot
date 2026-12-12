from __future__ import annotations

import textwrap

from bitroot.domain.models import ImportRef, ParsedFile, ParseStatus
from bitroot.parser.typescript import parse_javascript, parse_typescript


def ts(code: str, path: str = "m.ts") -> ParsedFile:
    return parse_typescript(path, textwrap.dedent(code).lstrip().encode())


def summary(result: ParsedFile) -> list[tuple[str, str, int, int]]:
    return [(s.kind.value, s.qualified_name, s.start_line, s.end_line) for s in result.symbols]


def test_declarations_of_every_kind() -> None:
    result = ts("""
        export function add(a: number, b: number): number { return a + b; }
        export default class Svc<T> extends Base<T> {
          private x = 1;
          async fetch(id: string): Promise<void> {
            function helper() {}
          }
          get name() { return ""; }
          handler = (e: Event) => {};
        }
        export interface Props<T> { label: string }
        export type Id = string | number;
        enum Color { Red }
        abstract class Shape { abstract area(): number; }
        function* gen() {}
    """)
    assert result.status is ParseStatus.PARSED
    assert summary(result) == [
        ("function", "add", 1, 1),
        ("class", "Svc", 2, 9),
        ("method", "Svc.fetch", 4, 6),
        ("function", "Svc.fetch.helper", 5, 5),
        ("method", "Svc.name", 7, 7),
        ("method", "Svc.handler", 8, 8),
        ("interface", "Props", 10, 10),
        ("type", "Id", 11, 11),
        ("enum", "Color", 12, 12),
        ("class", "Shape", 13, 13),
        ("method", "Shape.area", 13, 13),
        ("function", "gen", 14, 14),
    ]


def test_signatures_keep_generics_and_drop_body_openers() -> None:
    result = ts("""
        export interface Props<T> { label: T }
        export class Box<T> extends Base<T> {}
        export const toId = (value: string): Id => value;
        export type Pair<A, B> = [A, B];
    """)
    assert [s.signature for s in result.symbols] == [
        "export interface Props<T>",
        "export class Box<T> extends Base<T>",
        "export const toId = (value: string): Id",
        "export type Pair<A, B> = [A, B]",
    ]


def test_const_functions_and_object_methods() -> None:
    result = ts("""
        const a = () => 1;
        let b = function () {};
        const c = 42;
        const d = { method() {} };
    """)
    assert [s.qualified_name for s in result.symbols] == ["a", "b"]


def test_jsdoc_is_attached_only_when_adjacent() -> None:
    result = ts("""
        /**
         * Adds numbers.
         * @param a first
         */
        export function add(a: number) {}

        /** Detached. */

        function lonely() {}
        // line comment
        function plain() {}
    """)
    assert [(s.name, s.doc) for s in result.symbols] == [
        ("add", "Adds numbers."),
        ("lonely", None),
        ("plain", None),
    ]


def test_imports_of_every_form() -> None:
    result = ts("""
        import React, { useState as uS, type FC } from "react";
        import * as path from "node:path";
        import "./side.css";
        export { a, b as c } from "./re";
        export * from "./all";
        const fs = require("fs");
        const lazy = () => import("./lazy");
        const notImport = load("x");
    """)
    assert result.imports == [
        ImportRef("react", "default", "React", 1),
        ImportRef("react", "useState", "uS", 1),
        ImportRef("react", "FC", None, 1),
        ImportRef("node:path", "*", "path", 2),
        ImportRef("./side.css", None, None, 3),
        ImportRef("./re", "a", None, 4),
        ImportRef("./re", "b", "c", 4),
        ImportRef("./all", "*", None, 5),
        ImportRef("fs", None, "fs", 6),
        ImportRef("./lazy", None, None, 7),
    ]


def test_tsx_requires_tsx_grammar() -> None:
    code = "export const Button = ({ label }: Props) => <button>{label}</button>;\n"
    assert ts(code, "Button.tsx").status is ParseStatus.PARSED
    assert ts(code, "Button.ts").status is ParseStatus.PARTIAL  # JSX is invalid in .ts


def test_javascript_with_jsx_and_commonjs() -> None:
    code = b"const x = require('y');\nexport const C = () => <div/>;\nclass K { m() {} }\n"
    result = parse_javascript("a.jsx", code)
    assert result.status is ParseStatus.PARSED
    assert summary(result) == [
        ("function", "C", 2, 2),
        ("class", "K", 3, 3),
        ("method", "K.m", 3, 3),
    ]
    assert result.imports == [ImportRef("y", None, "x", 1)]


def test_syntax_errors_give_partial_results() -> None:
    result = ts("function ok() {}\nfunction broken( {\n")
    assert result.status is ParseStatus.PARTIAL
    assert result.symbols[0].name == "ok"


def test_module_level_constants() -> None:
    result = ts("""
        export const API_ROUTES = { refund: "/refund" };
        const MAX_ITEMS = 50;
        const lower = 1;
        let NOT_CONST = 2;
        const handler = () => 1;
        function g() { const INNER = 3; }
    """)
    constants = [
        (s.qualified_name, s.start_line) for s in result.symbols if s.kind.value == "constant"
    ]
    assert constants == [("API_ROUTES", 1), ("MAX_ITEMS", 2)]
    assert ("function", "handler", 5, 5) in summary(result)
