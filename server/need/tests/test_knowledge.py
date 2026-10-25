from datetime import UTC, datetime

from beliefnav_core.schemas import maps as m
from beliefnav_need.cards import cards
from beliefnav_need.knowledge import KnowledgeRules, apply


def node(i, label, kind=m.SceneKind.ROOM, caption=""):
    return m.SceneNode(
        id=i,
        kind=kind,
        floor=5,
        xyz=[0.0, 0.0, 0.0],
        nav_node="n0",
        label=label,
        caption=caption,
        affordances=["existing"] if i == "a" else [],
        updated_at=datetime(2026, 10, 25, tzinfo=UTC),
    )


SCENE = m.SceneGraph(
    schema_version="1.0.0",
    building_id="b",
    map_version="b_v1-aaaa",
    nodes=[
        node("a", "Dr. X (S-501)", caption="Faculty page: Dr. X"),
        node("b", "Ladies rest room, staff only"),
        node("c", "Gents rest room"),
        node("d", "Drinking water", kind=m.SceneKind.POI),
    ],
)
HOURS = [{"days": [1, 2, 3, 4, 5, 6], "open": "09:00", "close": "17:00"}]
RULES = KnowledgeRules.model_validate(
    {
        "building_id": "b",
        "help_desk": "a",
        "rules": [
            {
                "name": "faculty",
                "match": {"kinds": ["ROOM"], "caption": "Faculty page"},
                "hours": HOURS,
                "affordances": ["meet faculty", "existing"],
            },
            {
                "name": "washrooms",
                "match": {"kinds": ["ROOM"], "label": "rest room"},
                "affordances": ["washroom"],
            },
            {
                "name": "staff",
                "match": {"kinds": ["ROOM"], "label": "rest room.*staff"},
                "access": "STAFF",
            },
            {
                "name": "water",
                "match": {"kinds": ["POI"], "label": "^drinking water"},
                "affordances": ["drinking water"],
            },
        ],
    }
)


def test_rules_set_hours_access_and_add_affordances_in_order():
    scene, touched = apply(SCENE, RULES)
    by = {n.id: n for n in scene.nodes}
    assert by["a"].affordances == ["existing", "meet faculty"]
    assert by["a"].knowledge.hours[0].close == "17:00"
    assert by["b"].affordances == ["washroom"]
    assert by["b"].knowledge.access == m.Access.STAFF
    assert by["c"].knowledge.access == m.Access.PUBLIC
    assert by["d"].affordances == ["drinking water"]  # labels match without case
    assert touched == {
        "faculty": ["a"],
        "washrooms": ["b", "c"],
        "staff": ["b"],
        "water": ["d"],
    }


def test_staff_only_places_are_not_offered():
    scene, _ = apply(SCENE, RULES)
    assert [c.id for c in cards(scene)] == ["a", "c", "d"]


def test_the_rules_file_of_the_pj_block_loads():
    from beliefnav_core.paths import repo_root

    r = KnowledgeRules.load(repo_root() / "server/need/configs/bmsce_pj.json")
    assert r.help_desk == "s_room_iseofficeugandpg" and len(r.rules) > 10


def test_places_entered_twice_become_one():
    from beliefnav_need.knowledge import kind_key, merge_duplicates

    def poi(i, label, x, aff=(), floor=5):
        n = node(i, label, kind=m.SceneKind.POI)
        return n.model_copy(
            update={"xyz": [x, 0.0, 0.0], "affordances": list(aff), "floor": floor}
        )

    scene = SCENE.model_copy(
        update={
            "nodes": [
                poi("s_n5_1", "Drinking water 507", 0.0),
                poi("s_poi_f5_9", "Drinking water", 0.4, ["drinking water"]),
                poi("s_poi_f5_8", "Drinking water", 1.7),  # 1.3 m on: joins
                poi("s_poi_f5_7", "Lift", 0.1),
                poi("s_poi_f5_6", "Lift", 0.2),
                poi("s_poi_f6_1", "Drinking water", 0.0, floor=6),
                poi("s_poi_f5_5", "Bench", 0.2),
            ]
        }
    )
    assert kind_key("Shoe racks lab 504") == "shoe rack lab"
    new, merged = merge_duplicates(scene, 1.5, ("lift", "stair"))
    assert merged == [("s_n5_1", ["s_poi_f5_8", "s_poi_f5_9"])]
    kept = next(n for n in new.nodes if n.id == "s_n5_1")
    assert kept.aliases == ["Drinking water"]
    assert kept.affordances == ["drinking water"]
    assert {n.id for n in new.nodes} == {
        "s_n5_1",
        "s_poi_f5_7",
        "s_poi_f5_6",
        "s_poi_f6_1",
        "s_poi_f5_5",
    }
