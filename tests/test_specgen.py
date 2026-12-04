from specgen.generator import FlawedGenerator, TemplateGenerator
from specgen.loop import run
from specgen.spec import extract_operations, load_spec
from specgen.validator import validate

SPEC = "examples/petstore.json"


def ops():
    return extract_operations(load_spec(SPEC))


def test_extracts_operations_with_fallback_ids():
    o = ops()
    assert len(o) == 4
    ids = {x.operation_id for x in o}
    assert {"listPets", "createPet", "getPetById", "deletePetsPetId"} == ids


def test_template_output_is_valid_first_time():
    res = run(ops(), TemplateGenerator())
    assert res.ok and res.iterations == 1


def test_validator_catches_each_flaw():
    xml = FlawedGenerator().generate(ops())
    rules = {i.rule for i in validate(xml, ops())}
    assert {"R002", "R004", "R005", "R006"} <= rules


def test_repair_loop_converges_on_flawed_generator():
    res = run(ops(), FlawedGenerator())
    assert res.ok
    assert res.iterations >= 2
    assert len(res.history[0]) > 0 and len(res.history[-1]) == 0


def test_malformed_xml_is_regenerated():
    gen = TemplateGenerator()
    issues = validate("<mule><flow>", ops())
    assert issues[0].rule == "R001"
    fixed = gen.repair("<mule><flow>", issues, ops())
    assert validate(fixed, ops()) == []


def test_loop_reports_failure_when_repair_cannot_converge():
    class Stuck(FlawedGenerator):
        def repair(self, xml_text, issues, ops):
            return xml_text  # never fixes anything

    res = run(ops(), Stuck(), max_iters=2)
    assert not res.ok and res.iterations == 2


def test_path_params_become_uri_params():
    xml = TemplateGenerator().generate(ops())
    assert "attributes.uriParams.petId" in xml
