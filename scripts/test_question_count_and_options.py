import sys
import unittest
from pathlib import Path

base_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(base_dir / "services" / "ai-service"))
sys.path.insert(0, str(base_dir / "services" / "ai-service" / "src"))

from src.generator import QuestionGenerator

class TestQuestionCountAndOptions(unittest.TestCase):
    def setUp(self):
        self.generator = QuestionGenerator()

    def test_normalize_options_string_list(self):
        raw = [{
            "question": "Câu hỏi test 1",
            "options": ["A. Đáp án 1", "B. Đáp án 2", "C. Đáp án 3", "D. Đáp án 4"],
            "correctAnswerId": "A",
            "bloomLevel": "Nhận biết",
        }]
        norm = self.generator._normalize_questions(raw, [], "tb-test", "Chương 1")
        opts = norm[0]["options"]
        self.assertEqual(len(opts), 4)
        self.assertEqual(opts[0]["label"], "A")
        self.assertEqual(opts[0]["text"], "Đáp án 1")
        self.assertEqual(opts[1]["label"], "B")
        self.assertEqual(opts[1]["text"], "Đáp án 2")
        self.assertEqual(norm[0]["correctAnswerId"], "opt-a")

    def test_normalize_options_missing(self):
        raw = [{
            "question": "Câu hỏi test 2 không có options",
            "bloomLevel": "Thông hiểu",
        }]
        norm = self.generator._normalize_questions(raw, [], "tb-test", "Chương 1")
        opts = norm[0]["options"]
        self.assertEqual(len(opts), 4)
        self.assertEqual([o["label"] for o in opts], ["A", "B", "C", "D"])

    def test_normalize_options_dict(self):
        raw = [{
            "question": "Câu hỏi test 3 dict options",
            "options": {"A": "Val A", "B": "Val B", "C": "Val C", "D": "Val D"},
            "correctAnswerId": "opt-b",
            "bloomLevel": "Vận dụng",
        }]
        norm = self.generator._normalize_questions(raw, [], "tb-test", "Chương 1")
        opts = norm[0]["options"]
        self.assertEqual(len(opts), 4)
        self.assertEqual(opts[0]["label"], "A")
        self.assertEqual(opts[0]["text"], "Val A")
        self.assertEqual(norm[0]["correctAnswerId"], "opt-b")

    def test_question_count_preservation(self):
        # 80 items requested and provided
        raw = [
            {
                "question": f"Câu hỏi {i+1}",
                "bloomLevel": "Nhận biết" if i < 20 else ("Thông hiểu" if i < 40 else ("Vận dụng" if i < 60 else "Phân tích")),
                "options": [f"Opt {i+1}-A", f"Opt {i+1}-B", f"Opt {i+1}-C", f"Opt {i+1}-D"]
            }
            for i in range(80)
        ]
        bloom_matrix = {"nhanBiet": 20, "thongHieu": 20, "vanDung": 20, "phanTich": 20}
        norm = self.generator._normalize_questions(
            raw, [], "tb-test", "Chương 1",
            expected_total=80,
            bloom_matrix=bloom_matrix
        )
        self.assertEqual(len(norm), 80)

if __name__ == "__main__":
    unittest.main()
