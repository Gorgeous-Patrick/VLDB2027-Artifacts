"""Map closed recursive-call certificate rules to exact helper query AST nodes.

This offline compiler-evidence adapter is intentionally narrower than the
regular SQLBlock member mapper. It recomputes the closed recursive helper
certificate from the actual AST, verifies the emitted call-block descriptor
against that exact certificate, then maps the certificate's two structurally
identified query assignments to source coordinates. It never guesses from
rule order alone: the compiler grammar's rule semantics and origin relation
must reproduce exactly, the first read must match the certificate location,
the block must contain precisely the rules selected by its condition class,
and the member shape must be the certificate identity plus the rule ID.

Unsupported or ambiguous inputs return an empty list. No app names, source
regexes, or reconstructed path-shape hashes are used.
"""
from __future__ import annotations

import hashlib
from pathlib import Path


def _statements(body, semi_type):
    if type(body) not in (list, tuple):
        return None
    return [node for node in body if not isinstance(node, semi_type)]


def _location(node):
    loc = getattr(node, "loc", None)
    if loc is None:
        return None
    file_name = getattr(loc, "mod_path", None)
    line = getattr(loc, "first_line", None)
    column = getattr(loc, "col_start", None)
    if (type(file_name) is not str or not file_name
            or type(line) is not int or line < 1
            or type(column) is not int or column < 1):
        return None
    path = Path(file_name)
    if path.is_symlink() or not path.is_file():
        return None
    path = path.resolve()
    return {"file": str(path), "line": line, "column": column,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def _same_location(actual, expected):
    if type(expected) is not dict:
        return False
    file_name = expected.get("file")
    if type(file_name) is not str:
        return False
    path = Path(file_name)
    try:
        normalized = str(path.resolve(strict=True))
    except (OSError, RuntimeError):
        return False
    return (actual["file"] == normalized
            and actual["line"] == expected.get("line")
            and actual["column"] == expected.get("column"))


def _semantic_certificate_matches(actual, supplied):
    if type(actual) is not dict or type(supplied) is not dict:
        return False
    # Recomputed source identity is authoritative. Compare every field emitted
    # by the closed grammar; enriched SQL templates/region fields may coexist.
    return all(supplied.get(key) == value for key, value in actual.items())


def _query_assignments(arch, helper, forecast_target, semi_type, assignment_type,
                       edge_ref_type, if_type, for_type):
    from jaclang.runtime.ttg_access_plan import AccessCompiler

    body = _statements(AccessCompiler.body(helper), semi_type)
    if body is None or len(body) != 6:
        return None
    try:
        if forecast_target == "activation":
            if not isinstance(body[0], if_type) or not isinstance(body[5], for_type):
                return None
            first = body[3]
            inner = _statements(body[5].body, semi_type)
            if inner is None or len(inner) != 6:
                return None
            second = inner[0]
        elif forecast_target == "continuation":
            if not isinstance(body[4], if_type):
                return None
            first = body[1]
            inner = _statements(body[4].body, semi_type)
            if inner is None or len(inner) != 4:
                return None
            second = inner[1]
        else:
            return None
    except (AttributeError, IndexError, TypeError):
        return None
    result = [first, second]
    if any(not isinstance(statement, assignment_type)
           or not isinstance(getattr(statement, "value", None), edge_ref_type)
           for statement in result):
        return None
    locations = [{"assignment": _location(statement),
                  "query": _location(statement.value)} for statement in result]
    if any(location["assignment"] is None or location["query"] is None
           for location in locations):
        return None
    if len({(row["query"]["file"], row["query"]["line"], row["query"]["column"])
            for row in locations}) != 2:
        return None
    return locations


def map_recursive_members(arch, descriptor, cert):
    """Return source-map rows for one exact recursive call-block descriptor.

    Rows are compatible with catalog member source maps and include the native
    descriptor identity token, never an ordinary path hash. ``[]`` means the
    source/descriptor did not satisfy the current closed proof.
    """
    try:
        from jaclang.compiler.frontend import unitree as u
        from jaclang.runtime.ttg_recursive_calls import compile_recursive_call_certificate

        if type(descriptor) is not dict or type(cert) is not dict:
            return []
        helper_name = cert.get("helper_name")
        if type(helper_name) is not str or not helper_name:
            return []
        methods = [method for method in arch.get_methods()
                   if method.py_resolve_name() == helper_name]
        if len(methods) != 1:
            return []
        helper = methods[0]
        actual = compile_recursive_call_certificate(arch, helper)
        if actual is None or not _semantic_certificate_matches(actual, cert):
            return []

        digest = actual.get("source_digest")
        if (type(digest) is not str or len(digest) != 64
                or any(ch not in "0123456789abcdef" for ch in digest.lower())):
            return []
        if (descriptor.get("source_key") != digest
                or descriptor.get("certificate_key") != digest
                or descriptor.get("kind") != "finite"
                or descriptor.get("ability") != helper_name
                or descriptor.get("conditional_entry") is not True):
            return []

        base_id = "call-block:" + digest[:24]
        block_id = descriptor.get("block_id")
        if block_id == base_id:
            conditional_class = False
        elif block_id == base_id + ":continuation":
            conditional_class = True
        else:
            return []

        rules = actual.get("rules")
        if type(rules) is not list or len(rules) != 2:
            return []
        if [rule.get("rule_id") for rule in rules] != [0, 1]:
            return []
        if rules[0].get("origin_rule") is not None:
            return []
        if (actual.get("forecast_target") == "activation"
                and (rules[1].get("origin_rule") != 0
                     or any(rule.get("conditional_transition") is not False for rule in rules))):
            return []
        if (actual.get("forecast_target") == "continuation"
                and (rules[0].get("conditional_transition") is not False
                     or rules[1].get("origin_rule") is not None
                     or rules[1].get("conditional_transition") is not True)):
            return []

        expected_rules = [rule for rule in rules
                          if rule.get("conditional_transition") is conditional_class]
        if not expected_rules:
            return []
        expected_members = [dict(member_id=str(rule["rule_id"]),
                                 native_shape_key=digest + ":" + str(rule["rule_id"]),
                                 required=True)
                            for rule in expected_rules]
        members = descriptor.get("members")
        if type(members) is not list or members != expected_members:
            return []
        expected_ids = [member["member_id"] for member in expected_members]
        if descriptor.get("member_ids") != expected_ids:
            return []

        locations = _query_assignments(
            arch, helper, actual.get("forecast_target"), u.Semi, u.Assignment,
            u.EdgeRefTrailer, u.IfStmt, u.InForStmt)
        if (locations is None
                or not _same_location(locations[0]["assignment"], actual.get("first_read_location"))):
            return []

        # The closed certificate compiler assigns rule IDs in these two query
        # positions. Recomputing it above proves the exact hops, predicate
        # operands/types, source types and origin-rule relationship for both.
        rows = []
        for rule in expected_rules:
            rule_id = rule["rule_id"]
            location = locations[rule_id]["query"]
            rows.append(dict(
                block_id=block_id,
                member_id=str(rule_id),
                rule_id=rule_id,
                native_shape_key=digest + ":" + str(rule_id),
                certificate_key=digest,
                source_file=location["file"],
                source_sha256=location["sha256"],
                line=location["line"],
                column=location["column"],
                ability=helper_name,
                source_type=rule["source_type"],
                hops=rule["hops"],
                predicates=rule.get("predicates", []),
                origin_rule=rule.get("origin_rule"),
                conditional_transition=rule.get("conditional_transition", False),
                evidence_method="compiler_ast"))
        return rows
    except (AttributeError, KeyError, OSError, RuntimeError, TypeError, ValueError):
        return []
