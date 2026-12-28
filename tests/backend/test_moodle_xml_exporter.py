import base64
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "services" / "exam-service" / "src"))

from exporters.moodle_xml_exporter import MoodleXMLExporter


class TestMoodleXMLExporter(unittest.TestCase):
    def _sample_questions(self):
        tiny_png_b64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
        return [
            {
                "id": "q1",
                "questionType": "SINGLE_CHOICE",
                "bloomLevel": "Thông hiểu",
                "question": "Tính tích phân $$\\int_0^1 x^2 dx$$ với điều kiện $a < b & c > 0$?",
                "options": [
                    {"id": "a", "label": "A", "text": "1/3"},
                    {"id": "b", "label": "B", "text": "1/2"},
                ],
                "correctAnswerId": "a",
                "explanation": "Nguyên hàm của x^2 là x^3/3.",
                "imageUrl": f"data:image/png;base64,{tiny_png_b64}",
                "points": 1.0,
            },
            {
                "id": "q2",
                "questionType": "MULTIPLE_RESPONSE",
                "bloomLevel": "Vận dụng",
                "question": "Chọn các phát biểu đúng về giao thức HTTP:",
                "options": [
                    {"id": "o1", "label": "A", "text": "Hoạt động ở tầng ứng dụng"},
                    {"id": "o2", "label": "B", "text": "Phi trạng thái (Stateless)"},
                    {"id": "o3", "label": "C", "text": "Chạy cố định ở tầng vật lý"},
                ],
                "correctAnswerIds": ["o1", "o2"],
                "explanation": "HTTP là giao thức tầng ứng dụng và phi trạng thái.",
            },
            {
                "id": "q3",
                "questionType": "TRUE_FALSE_GROUP",
                "bloomLevel": "Phân tích",
                "question": "Đánh giá các nhận định sau về Moodle XML:",
                "statements": [
                    {"id": "s1", "label": "a", "text": "Hỗ trợ UTF-8", "isCorrect": True},
                    {"id": "s2", "label": "b", "text": "Không hỗ trợ LaTeX", "isCorrect": False},
                ],
            },
            {
                "id": "q4",
                "questionType": "SHORT_ANSWER",
                "bloomLevel": "Nhận biết",
                "question": "Cổng mặc định của HTTPS là bao nhiêu?",
                "shortAnswer": "443",
            },
            {
                "id": "q5",
                "questionType": "MATCHING",
                "bloomLevel": "Thông hiểu",
                "question": "Ghép khái niệm với mô tả tương ứng:",
                "matchingPairs": [
                    {"id": "m1", "leftText": "REST", "rightText": "Kiến trúc API"},
                    {"id": "m2", "leftText": "XML", "rightText": "Ngôn ngữ đánh dấu"},
                ],
            },
            {
                "id": "q6",
                "questionType": "ESSAY",
                "bloomLevel": "Vận dụng cao",
                "question": "Phân tích ưu điểm của kiến trúc Microservices.",
                "sampleAnswer": "Tách biệt dịch vụ, dễ mở rộng.",
                "essayRubric": [{"step": "Nêu đúng 3 ưu điểm", "score": 2.0}],
            },
            {
                "id": "q7",
                "questionType": "GROUP_PASSAGE",
                "bloomLevel": "Thông hiểu",
                "passageData": {
                    "id": "p1",
                    "title": "Đoạn văn UTH",
                    "content": "Trường ĐH GTVT TP.HCM sử dụng Moodle cho courses.ut.edu.vn.",
                },
                "question": "Hệ thống courses.ut.edu.vn dùng nền tảng nào?",
                "options": [
                    {"id": "p_a", "label": "A", "text": "Moodle"},
                    {"id": "p_b", "label": "B", "text": "WordPress"},
                ],
                "correctAnswerId": "p_a",
            },
        ]

    def test_all_seven_question_types_valid_moodle_xml(self):
        xml_str = MoodleXMLExporter.export_moodle_xml(
            title="Kiểm tra UTH Courses",
            questions=self._sample_questions(),
            include_explanation=True,
            true_false_mode="cloze",
        )
        root = ET.fromstring(xml_str.encode("utf-8"))
        self.assertEqual(root.tag, "quiz")

        q_nodes = root.findall("question")
        types = [q.attrib.get("type") for q in q_nodes]
        self.assertEqual(types[0], "category")
        self.assertIn("multichoice", types)
        self.assertIn("cloze", types)
        self.assertIn("shortanswer", types)
        self.assertIn("matching", types)
        self.assertIn("essay", types)

        # Verify LaTeX + embedded base64 image preserved
        q1_node = q_nodes[1]
        q1_text = q1_node.find("./questiontext/text").text
        self.assertIn("$$\\int_0^1 x^2 dx$$", q1_text)
        self.assertIn("@@PLUGINFILE@@/", q1_text)
        file_el = q1_node.find("./questiontext/file")
        self.assertIsNotNone(file_el)
        self.assertGreater(len(base64.b64decode(file_el.text)), 10)

        # Verify MULTIPLE_RESPONSE fractions sum to 100
        q2_node = q_nodes[2]
        self.assertEqual(q2_node.findtext("single"), "false")
        fractions = [float(a.attrib["fraction"]) for a in q2_node.findall("answer")]
        self.assertAlmostEqual(sum(fractions), 100.0, places=2)

        # Verify ESSAY graderinfo rubric
        essay_node = next(q for q in q_nodes if q.attrib.get("type") == "essay")
        self.assertIn("Nêu đúng 3 ưu điểm", essay_node.findtext("./graderinfo/text"))

    def test_true_false_split_mode(self):
        xml_str = MoodleXMLExporter.export_moodle_xml(
            title="Test Split TF",
            questions=[self._sample_questions()[2]],
            true_false_mode="split",
        )
        root = ET.fromstring(xml_str.encode("utf-8"))
        tf_nodes = [q for q in root.findall("question") if q.attrib.get("type") == "truefalse"]
        self.assertEqual(len(tf_nodes), 2)


if __name__ == "__main__":
    unittest.main()
