"""Reviewed eleven-column recursive relationship + payload exchange contract.

Evidence: stopped JDrive pilot Base cell, business PID 3152497, sequence 60;
canonical batch SHA256 72ad2e0375fd26ef54a53c907cd4d171ef9746a6f3fa4d62ac3ac69d3261df41.
The immutable full-direct runtime ttg_output_tree.py compile_tree_sql lines
580-595 explicitly projects IDs/relationships plus source.props/target.props.
validate_tree_rows lines 657-674 consumes columns 7/8 as source/target ordinary
properties and columns 9/10 as source dispatch metadata. This is combined,
not ID-only or control. The prior classifier recognized a twelve-column
rule_id variant and one obsolete exact JDrive batch hash.

Recognition below is by the explicit final projection and payload provenance,
not the full batch hash, alias numbering, parameter names, or fixture size.
Unrecognized SQL still raises; legacy classifiers are not modified.
"""

import re

REVIEWED_EXAMPLE_SHA256 = '72ad2e0375fd26ef54a53c907cd4d171ef9746a6f3fa4d62ac3ac69d3261df41'
COLUMNS = ('origin_id', 'target_id', 'edge_id', 'arch_type', 'arch_module',
           'ord', 'arity', 'source_props', 'target_props', 'source_type', 'source_module')
SLOT = r'(?::[A-Za-z_][A-Za-z_0-9]*|\$[0-9]+)'


def surface(text):
    """Positions outside SQL quotes/parentheses; generated SQL has no comments."""
    depth, quote, index = 0, None, 0
    while index < len(text):
        char = text[index]
        if quote is not None:
            if char == quote:
                if index + 1 < len(text) and text[index + 1] == quote:
                    index += 2
                    continue
                quote = None
        elif char in ("'", '"'):
            quote = char
        elif char == '(':
            if depth == 0:
                yield index
            depth += 1
        elif char == ')':
            depth -= 1
            if depth < 0:
                raise ValueError('Malformed generated SQL parentheses')
            if depth == 0:
                yield index
        elif depth == 0:
            yield index
        index += 1
    if depth or quote is not None:
        raise ValueError('Unterminated generated SQL')


def word_position(text, word):
    for position in surface(text):
        if (text.startswith(word, position) and
                (position == 0 or not (text[position - 1].isalnum() or text[position - 1] == '_')) and
                (position + len(word) == len(text) or not
                 (text[position + len(word)].isalnum() or text[position + len(word)] == '_'))):
            return position
    raise ValueError('Missing generated SQL keyword: ' + word)


def projection(body):
    if not body.startswith('SELECT '):
        raise ValueError('Unknown recursive output SELECT')
    end = word_position(body, 'FROM')
    text = body[7:end].strip()
    commas = [position for position in surface(text) if text[position] == ',']
    bounds = [-1, *commas, len(text)]
    return [text[a + 1:b].strip() for a, b in zip(bounds, bounds[1:])], body[end:]


def column(expression):
    match = re.fullmatch(r'"([A-Za-z_][A-Za-z_0-9]*)"\."([A-Za-z_][A-Za-z_0-9]*)" AS "([A-Za-z_][A-Za-z_0-9]*)"', expression)
    if not match:
        raise ValueError('Unreviewed recursive output expression')
    return match.groups()


def reviewed_tree(sql):
    if not sql.startswith('WITH RECURSIVE ') or '--' in sql or '/*' in sql:
        raise ValueError('Not the reviewed recursive output contract')
    final = sql[word_position(sql, 'SELECT'):]
    prefix = 'SELECT * FROM ('
    if not final.startswith(prefix):
        raise ValueError('Unknown recursive output wrapper')
    close = next((i for i in surface(final) if final[i] == ')'), None)
    if close is None:
        raise ValueError('Missing recursive output wrapper close')
    body, tail = final[len(prefix):close], final[close + 1:]
    columns = ', '.join('"' + name + '"' for name in COLUMNS)
    tail_pattern = (r' AS "_set" \(' + re.escape(columns) +
        r'\) ORDER BY "origin_id" ASC, "ord" ASC LIMIT CAST\(' + SLOT + r' AS bigint\);?')
    if not re.fullmatch(tail_pattern, tail):
        raise ValueError('Unknown recursive output column/order/bound contract')
    outputs, sources = projection(body)
    fields = [column(expr) for expr in outputs]
    if tuple(item[2] for item in fields) != COLUMNS:
        raise ValueError('Unknown recursive final projection')
    expected_fields = ('origin_id', 'target_id', 'edge_id', 'arch_type', 'arch_module',
                       'ord', 'arity', 'props', 'target_props', 'arch_type', 'arch_module')
    if tuple(item[1] for item in fields) != expected_fields:
        raise ValueError('Recursive output payload is not projected from reviewed columns')
    origin, path, source = fields[0][0], fields[1][0], fields[7][0]
    if (len({origin, path, source}) != 3 or
            any(fields[index][0] != path for index in (1, 2, 3, 4, 5, 6, 8)) or
            any(fields[index][0] != source for index in (7, 9, 10))):
        raise ValueError('Recursive output alias provenance mismatch')
    source_prefix = (r'FROM "[A-Za-z_][A-Za-z_0-9]*" AS "' + re.escape(origin) +
        r'" INNER JOIN "anchors" AS "' + re.escape(source) + r'" ON \("' +
        re.escape(source) + r'"\."id" = "' + re.escape(origin) +
        r'"\."origin_id"\) LEFT JOIN LATERAL \(')
    joined = re.match(source_prefix, sources)
    if joined is None:
        raise ValueError('Source payload is not read from the origin anchor')
    lateral_close = next((i for i in surface(sources) if sources[i] == ')' and i >= joined.end()), None)
    if lateral_close is None:
        raise ValueError('Missing lateral payload projection')
    lateral = sources[joined.end():lateral_close]
    suffix = sources[lateral_close + 1:]
    if not re.fullmatch(r' AS "' + re.escape(path) + r'" ON CAST\(' + SLOT + r' AS boolean\)', suffix):
        raise ValueError('Unknown lateral output boundary')
    path_outputs, path_sources = projection(lateral)
    if len(path_outputs) != 7:
        raise ValueError('Unknown lateral output width')
    payload = column(path_outputs[-1])
    target = column(path_outputs[0])
    if payload != (target[0], 'props', 'target_props') or target[1:] != ('id', 'target_id'):
        raise ValueError('Target payload is not the relationship target anchor props')
    # Both target identity and properties must originate from the same ordinary
    # anchors table joined by the compiler, not a fabricated alias/constant.
    if not re.search(r'INNER JOIN "anchors" AS "' + re.escape(target[0]) + r'" ON ', path_sources):
        raise ValueError('Target payload anchor provenance missing')
    return True


# Actual Sequelize 6.37.7 connection initialization/dialect type catalog SQL.
# These return configuration/type metadata, not application objects or edges.
SEQUELIZE_INITIALIZATION = {
    "SET client_min_messages TO warning;SET TIME ZONE INTERVAL '+00:00' HOUR TO MINUTE;",
    "WITH ranges AS ( SELECT pg_range.rngtypid, pg_type.typname AS rngtypname, pg_type.typarray AS rngtyparray, pg_range.rngsubtype FROM pg_range LEFT OUTER JOIN pg_type ON pg_type.oid = pg_range.rngtypid)SELECT pg_type.typname, pg_type.typtype, pg_type.oid, pg_type.typarray, ranges.rngtypname, ranges.rngtypid, ranges.rngtyparray FROM pg_type LEFT OUTER JOIN ranges ON pg_type.oid = ranges.rngsubtype WHERE (pg_type.typtype IN('b', 'e'));",
}


# The existing Fig7 reader canonicalizes string literals before classification.
# Preserve exactly these two statement structures, not a general SET/SELECT prefix.
SEQUELIZE_INITIALIZATION_CANONICAL = {
    re.sub(r'\s+', ' ', re.sub(r"'(?:''|[^'])*'", "'?'", sql)).strip()
    for sql in SEQUELIZE_INITIALIZATION
}


def classify_exchange(statements, views, *, legacy_classifier, statement_classifier):
    if len(statements)==1 and ' '.join(statements[0].split()) in (SEQUELIZE_INITIALIZATION | SEQUELIZE_INITIALIZATION_CANONICAL):
        return 'control', ['Exact Sequelize connection configuration or PostgreSQL dialect type-catalog query; includes pool reconnects during business requests.']
    try:
        return legacy_classifier(statements, views)
    except (ValueError, AssertionError):
        if len(statements) != 6 or any(statement_classifier(sql, views)[0] != 'control'
                                      for sql in statements[:5]):
            raise ValueError('Unreviewed exchange outside legacy or tree contract')
        reviewed_tree(statements[-1])
        return 'combined', ['Reviewed eleven-column recursive tree output: relationship IDs plus source and target ordinary properties; five control statements share this ReadyForQuery boundary.']
