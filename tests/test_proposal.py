import json
from pathlib import Path
import tempfile
import unittest

import proposal as p


class ProposalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog=p.read(p.ROOT/"portfolio/consultant.json")
        cls.profiles=p.read(p.ROOT/"portfolio/profiles.json")

    def match(self,text,matcher=None):
        return p.deal(text,self.catalog,self.profiles,matcher)

    def test_all_public_profiles_have_a_source_and_two_images(self):
        cases=p.portfolio(self.catalog)
        self.assertEqual(set(cases),set(self.profiles))
        for cid,profile in self.profiles.items():
            with self.subTest(case=cid):
                self.assertIsNotNone(p.confirmed_section(cases[cid],profile))
                self.assertGreaterEqual(len({v["path"] for v in profile["visuals"]}),2)
                for visual in profile["visuals"]:
                    self.assertTrue((p.ROOT/visual["path"]).is_file())

    def test_business_briefs(self):
        examples={"case-intake-classifier":"Очередь поддержки: классификация жалоб, приоритет и маршрут",
                  "case-community":"Нужна сводка дискуссий сообщества по темам и веткам",
                  "case-writer-rag":"Поиск по документам компании через RAG и Qdrant",
                  "case-meeting-intelligence":"Разобрать запись созвона и составить протокол с поручениями",
                  "case-lead-intake":"Telegram-бот для первичной квалификации лидов с передачей менеджеру",
                  "case-feedback-reputation":"Определять тональность отзывов на маркетплейсе",
                  "case-data-analyst":"Из Excel построить график выручки и сделать отчёт",
                  "case-employee-training":"Нужна аттестация и обучение персонала в Telegram",
                  "case-commercial-funnel":"Нужен поиск заказов и shortlist для воронки продаж",
                  "case-n8n-engineering":"Нужны диагностика и self-test сломанного workflow в n8n",
                  "case-public-consultant":"FAQ-виджет с ответами на частые вопросы на сайте"}
        for cid,brief in examples.items():
            with self.subTest(case=cid):
                result=self.match(brief)
                self.assertEqual(result["case_id"],cid)
                self.assertEqual(len(result["attachments"]),2)
                self.assertFalse(result["auto_send"])

    def test_unrelated_or_ambiguous(self):
        self.assertEqual(self.match("Нарисовать эмблему команды")["status"],"clarify")
        self.assertEqual(self.match("транскрипт и Qdrant")["status"],"clarify")
        self.assertEqual(self.match("просто API и ИИ")["attachments"],[])

    def test_solution_matcher_cannot_invent_evidence(self):
        phantom={"matched_cases":[{"case_id":"case-writer-rag"}]}
        self.assertEqual(self.match("Установить кондиционер",phantom)["status"],"clarify")
        self.assertEqual(self.match("транскрипт и Qdrant",phantom)["case_id"],"case-writer-rag")

    def test_visuals_change_with_request(self):
        a=self.match("Классификация обращений: схема n8n и уведомление в Telegram")
        b=self.match("Классификация обращений: приоритет в JSON, запись в NocoDB")
        self.assertNotEqual([v["path"] for v in a["attachments"]],[v["path"] for v in b["attachments"]])

    def test_export_attachments_and_text(self):
        with tempfile.TemporaryDirectory() as d:
            directory=Path(d)/"new"
            p.save_pack(directory,self.match("протокол встречи"))
            self.assertEqual(len(list(directory.glob("*.webp"))),2)
            self.assertTrue((directory/"reply.txt").read_text().startswith("Здравствуйте"))
            with self.assertRaises(ValueError):
                p.save_pack(directory,self.match("протокол встречи"))
