from app.vlm.response_parser import extract_json_object, parse_vlm_response

GOOD = {
    "observations": {"(0,0)": "red water", "(1,0)": "empty", "(0,1)": "blue water", "(1,1)": "clear water"},
    "reasoning": "Purple = red + blue.",
    "feasible": True,
    "commands": ["POUR (0,0) -> (1,0)", "POUR (0,1) -> (1,0)"],
}


def test_fenced_json_with_prose():
    text = 'Sure! Here is the plan:\n```json\n{"observations": {"(0,0)": "red water"}, "reasoning": "x", "feasible": true, "commands": ["POUR (0,0) -> (1,0)"]}\n```\nGood luck.'
    p = parse_vlm_response(text)
    assert p.ok and p.feasible is True
    assert p.commands == ["POUR (0,0) -> (1,0)"]
    assert p.observations == {"(0,0)": "red water"}


def test_bare_json():
    import json

    p = parse_vlm_response(json.dumps(GOOD))
    assert p.ok
    assert p.commands == GOOD["commands"]
    assert p.reasoning == "Purple = red + blue."


def test_braces_inside_strings_do_not_confuse_extraction():
    text = 'Plan {draft}: {"reasoning": "use {red} and }blue{", "feasible": false, "commands": []}'
    obj = extract_json_object(text)
    assert obj == {"reasoning": "use {red} and }blue{", "feasible": False, "commands": []}


def test_no_json_is_a_parse_error_not_an_exception():
    p = parse_vlm_response("I would pour the red cup into the blue cup.")
    assert not p.ok
    assert "No JSON" in p.error


def test_empty_response():
    assert not parse_vlm_response("").ok
    assert not parse_vlm_response(None).ok


def test_missing_or_wrong_types_are_reported():
    p = parse_vlm_response('{"observations": {}, "commands": "POUR (0,0) -> (1,0)"}')
    assert not p.ok
    assert "'feasible'" in p.error and "'commands'" in p.error


def test_infeasible_with_no_commands_is_valid():
    p = parse_vlm_response('{"observations": {}, "reasoning": "No blue cup.", "feasible": false, "commands": []}')
    assert p.ok and p.feasible is False and p.commands == []


def test_observation_keys_are_normalized():
    p = parse_vlm_response('{"observations": {"(0, 1)": "blue", "1,1": "empty", "(5,5)": "?"}, "feasible": true, "commands": []}')
    assert p.observations == {"(0,1)": "blue", "(1,1)": "empty"}
    assert p.unknown_observation_keys == ["(5,5)"]
