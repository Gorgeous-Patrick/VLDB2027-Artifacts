"""The three request-size generators from the sensitivity study, with seed 42."""

import random

KEY_WIDTH = 5


def _key(kind, index):
    return f"{kind}:{index:0{KEY_WIDTH}d}"


def _jdrive_fixture(n, seed):
    rng = random.Random(seed)

    # The oracle's fixed root alias is an importer key, not a stored Folder
    # field. Every stored name uses the same width at every new scale.
    def key(i):
        return "folder:0" if i == 0 else _key("folder", i)

    nodes = [
        dict(
            id=key(i),
            type="Folder",
            fields=dict(
                name=f"folder-{rng.getrandbits(32):08x}-{i:05d}",
                created_at="",
                updated_at="",
                trashed=i % 4 == 3,
            ),
        )
        for i in range(n)
    ]
    edges = [dict(source="@actor", target=key(0), type="Contains")]
    edges.extend(
        dict(source=key((i - 1) // 2), target=key(i), type="Contains")
        for i in range(1, n)
    )
    return dict(
        nodes=nodes,
        edges=edges,
        metadata=dict(
            scale=f"n{n}",
            seed=seed,
            controlled_family="fixed-binary-heap-quarter-trash-v1",
            physical_folders=n,
            trash_rule="zero-based heap index i % 4 == 3",
            historical255_equivalence=False,
            fixed_name_width=len(nodes[0]["fields"]["name"]),
        ),
        fixture_control=dict(
            seed=seed,
            total_folders=n,
            topology="binary_heap",
            trash_rule="i % 4 == 3",
            historical_fixture_reused=False,
        ),
    )


def _openmrs_fixture(n, seed):
    def set_key(i):
        return _key("set", i)

    def leaf_key(i):
        return _key("leaf", i)

    empty = _key("set", 99999)
    nodes = [
        dict(
            id=set_key(i),
            type="Concept",
            fields=dict(key=set_key(i), is_set=True, retired=i % 11 == 0),
        )
        for i in range(n)
    ]
    nodes += [
        dict(
            id=leaf_key(i),
            type="Concept",
            fields=dict(key=leaf_key(i), is_set=False, retired=i % 7 == 0),
        )
        for i in range(2 * n)
    ]
    nodes.append(
        dict(
            id=empty, type="Concept", fields=dict(key=empty, is_set=True, retired=False)
        )
    )
    edges = [dict(source="@actor", type="SuiteEntry", target=set_key(0))]
    for i in range(n):
        targets = [leaf_key(2 * i)]
        if 2 * i + 1 < n:
            targets.append(set_key(2 * i + 1))
        targets.append(leaf_key(2 * i + 1))
        if 2 * i + 2 < n:
            targets.append(set_key(2 * i + 2))
        if i == n - 1:
            targets += [set_key(1), set_key(0), empty]
        for order, target in enumerate(targets):
            key = f"member:{set_key(i)}:{order:02d}"
            nodes.append(
                dict(
                    id=key,
                    type="ConceptMember",
                    fields=dict(key=key, sort_weight=order * 10),
                )
            )
            edges.extend(
                [
                    dict(source=set_key(i), type="HasMember", target=key),
                    dict(source=key, type="MemberConcept", target=target),
                ]
            )
    rng = random.Random(seed)
    rng.shuffle(nodes)
    rng.shuffle(edges)
    return dict(
        nodes=nodes,
        edges=edges,
        metadata=dict(
            scale=f"n{n}",
            seed=seed,
            controlled_family="original-openmrs-heap-rule-fixed-keys-v1",
            heap_sets=n,
            set_nodes=n + 1,
            leaf_nodes=2 * n,
            shared_subset=True,
            cycle=True,
            retired_filter=False,
            key_width=KEY_WIDTH,
            historical255_equivalence=False,
            ordering="Original unique per-parent sort_weight order; shuffled physical import order",
        ),
    )


def _openfga_fixture(n, seed):
    def object_key(i):
        return _key("obj", i)

    shared, cycle = "group:shared", "group:cycle_"
    nodes = [
        dict(
            id=object_key(i),
            type="PermissionObject",
            fields=dict(key=object_key(i), kind="document" if i == 0 else "folder"),
        )
        for i in range(n)
    ]
    nodes += [
        dict(id=k, type="PermissionObject", fields=dict(key=k, kind="group"))
        for k in (shared, cycle)
    ]
    edges = [dict(source="@actor", type="SuiteEntry", target=object_key(0))]

    def grant(obj, user, expires=200):
        key = f"grant:{obj}:{user}"
        nodes.append(
            dict(
                id=key,
                type="DirectGrant",
                fields=dict(key=key, subject=user, not_before=0, expires=expires),
            )
        )
        edges.append(dict(source=obj, type="HasGrant", target=key))

    def link(a, b, position, relation="parent"):
        key = f"tuple:{a}:{position:02d}"
        nodes.append(
            dict(
                id=key,
                type="UsersetTuple",
                fields=dict(
                    key=key,
                    relation=relation,
                    position=position,
                    not_before=0,
                    expires=200,
                ),
            )
        )
        edges.extend(
            [
                dict(source=a, type="HasUserset", target=key),
                dict(source=key, type="TupleTarget", target=b),
            ]
        )

    for i in range(n):
        for position, child in enumerate((2 * i + 1, 2 * i + 2)):
            if child < n:
                link(object_key(i), object_key(child), position)
        if i >= n // 2:
            link(object_key(i), shared, 2, "member")
    grant(object_key(0), "alice")
    grant(object_key(n - 1), "bob")
    grant(shared, "expired", 50)
    link(shared, cycle, 0, "member")
    link(cycle, shared, 0, "member")
    rng = random.Random(seed)
    rng.shuffle(nodes)
    rng.shuffle(edges)
    return dict(
        nodes=nodes,
        edges=edges,
        metadata=dict(
            scale=f"n{n}",
            seed=seed,
            controlled_family="original-openfga-heap-rule-fixed-keys-v1",
            heap_objects=n,
            object_count=n + 2,
            bob_placement="Original rule: heap node n-1",
            shared_rule="Original rule: every i >= n//2 links the same shared group",
            cycle_rule="Shared group <-> cycle group, unchanged",
            key_width=KEY_WIDTH,
            historical255_equivalence=False,
            upstream_parallel_planner=False,
            evaluation="Original serial deterministic union subset; no visit-all modification",
        ),
    )


GENERATORS = {
    "jdrive": _jdrive_fixture,
    "openmrs_concept_set": _openmrs_fixture,
    "openfga_check": _openfga_fixture,
}
