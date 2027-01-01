from pr_review_load.slim import read_slim, slim_rows, write_slim


def test_slim_round_trip_drops_names_and_keeps_author_groups(tmp_path):
    base = {"repo": "o/r", "in_main_metrics": True, "agent_marked": False, "title": "secret"}
    records = [
        {**base, "number": 1, "author": "alice", "exclusion_reasons": ["backport_title:^x"]},
        {**base, "number": 2, "author": "bob"},
        {**base, "number": 3, "author": "alice"},
    ]
    closed = [{"repo": "o/r", "number": 4, "author": "bob", "in_merge_rate": True}]
    rows = slim_rows(records, closed, {"owner_type": "Organization", "stars": 5})
    path = tmp_path / "slim.csv.gz"
    write_slim(path, rows)
    first = path.read_bytes()
    write_slim(path, rows)
    assert path.read_bytes() == first

    back = read_slim(path)
    assert [r["author"] for r in back] == ["a0001", "a0002", "a0001", "a0002"]
    assert [r["merged"] for r in back] == [True, True, True, False]
    assert back[0]["exclusion_reasons"] == ["backport_title"]
    assert not {"alice", "bob", "secret"} & {v for r in back for v in r.values() if isinstance(v, str)}
