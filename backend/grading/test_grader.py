import copy,json,unittest
from pathlib import Path
from grader_common import grade_task,TASKS,color,apply,state,pour
EX=json.loads(Path(__file__).with_name("example_model.json").read_text())["tasks"]
class Tests(unittest.TestCase):
    def test_perfect(self):
        for t in TASKS:
            for mode in ("symbolic","verified"): self.assertEqual(grade_task(t,EX[t],mode)["total"],25)
    def test_empty(self):
        for t in TASKS: self.assertEqual(grade_task(t,[])["total"],0)
    def test_alternate_basic(self):
        rs=copy.deepcopy(EX["basic"]); a={"action":"pour","source":3,"destination":2}
        rs[0]["response"]["plan"]=[a,{"action":"finish"}];rs[0]["actions"]=[a,{"action":"finish"}]
        self.assertEqual(grade_task("basic",rs)["total"],25)
    def test_longer_basic(self):
        rs=copy.deepcopy(EX["basic"])
        a=[{"action":"pour","source":2,"destination":1},{"action":"pour","source":3,"destination":1}]
        a.append({"action":"finish"});rs[0]["response"]["plan"]=a;rs[0]["actions"]=a
        g=grade_task("basic",rs);self.assertEqual(g["scores"]["action_execution"],5);self.assertEqual(g["scores"]["goal_completion"],5)
    def test_wrong_spatial(self):
        rs=copy.deepcopy(EX["spatial"]);rs[1]["actions"]=[{"action":"pour","source":2,"destination":3}]
        g=grade_task("spatial",rs);self.assertEqual(g["total"],17.5)
    def test_infeasible_contamination(self):
        rs=copy.deepcopy(EX["adaptive"]);rs[2]["actions"]=[{"action":"pour","source":2,"destination":4}]
        g=grade_task("adaptive",rs)
        self.assertFalse(g["prompts"][2]["goal_satisfied"])
    def test_memory_error_state_tracks_real_actions(self):
        rs=copy.deepcopy(EX["memory"]);rs[0]["actions"]=[{"action":"pour","source":1,"destination":2}]
        g=grade_task("memory",rs)
        self.assertEqual(g["prompts"][1]["expected_state_before"]["1"],"empty")
        self.assertEqual(g["prompts"][1]["expected_state_before"]["2"],"brown")
    def test_verified_mismatch(self):
        rs=copy.deepcopy(EX["basic"]);rs[0]["verified_after"]["1"]="red"
        with self.assertRaises(ValueError): grade_task("basic",rs,"verified")
    def test_failed_action(self):
        rs=copy.deepcopy(EX["basic"]);rs[0]["actions"][0]["executed"]=False
        g=grade_task("basic",rs);self.assertEqual(g["scores"]["action_execution"],0);self.assertEqual(g["scores"]["goal_completion"],0)
    def test_protected_pour_replayed(self):
        rs=copy.deepcopy(EX["adaptive"]);rs[2]["actions"]=[{"action":"pour","source":4,"destination":1}]
        g=grade_task("adaptive",rs);self.assertEqual(g["prompts"][2]["state_after"]["4"],"empty");self.assertFalse(g["prompts"][2]["goal_satisfied"])
    def test_finish_required(self):
        rs=copy.deepcopy(EX["basic"])
        rs[0]["response"]["plan"].pop();rs[0]["actions"].pop()
        g=grade_task("basic",rs)
        self.assertEqual(g["scores"]["reasoning_planning"],0)
        self.assertEqual(g["scores"]["goal_completion"],0)
        self.assertEqual(g["scores"]["action_execution"],10)
    def test_skip_then_finish_invalid(self):
        rs=copy.deepcopy(EX["spatial"])
        rs[1]["actions"].append({"action":"finish"})
        g=grade_task("spatial",rs)
        self.assertFalse(g["prompts"][1]["goal_satisfied"])
    def test_clear_and_brown(self):
        self.assertEqual(color(("clear","red")),"red")
        self.assertEqual(color(("clear","clear")),"clear")
        self.assertEqual(color(("red","blue","yellow")),"brown")
        self.assertEqual(color(("black","clear")),"black")
        self.assertEqual(color(("green","red")),"brown")
    def test_plan_execution_mismatch_reported(self):
        rs=copy.deepcopy(EX["basic"])
        rs[0]["actions"]=[{"action":"pour","source":3,"destination":2},{"action":"finish"}]
        g=grade_task("basic",rs)
        self.assertFalse(g["prompts"][0]["plan_execution_consistent"])
        self.assertEqual(g["total"],25)
if __name__=="__main__": unittest.main()
