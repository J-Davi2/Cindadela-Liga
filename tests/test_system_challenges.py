from datetime import datetime, timedelta
from pathlib import Path
import tempfile
import unittest
from zoneinfo import ZoneInfo

from app.database import auth, system


LOCAL = ZoneInfo("America/Sao_Paulo")


class SystemChallengeTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.original_database_path = auth.DATABASE_PATH
        self.original_database_url = auth.DATABASE_URL
        self.original_system_database_url = system.DATABASE_URL
        auth.DATABASE_PATH = Path(self.temporary_directory.name) / "test.db"
        auth.DATABASE_URL = ""
        system.DATABASE_URL = ""
        auth.init_auth_db()
        system.init_system_db()

        for index in range(5):
            auth.create_user(
                f"Jogador {index}",
                f"jogador{index}",
                f"jogador{index}@example.com",
                "senha-segura-123",
            )
        self.users = auth.list_users()
        system.create_system_challenge(
            "NPC bugado",
            "Faça a missão e mande a prova no grupo.",
            10,
            self.users[0]["id"],
        )
        system.create_system_challenge(
            "Boss da resenha",
            "Complete o desafio sem colocar ninguém em risco.",
            20,
            self.users[0]["id"],
        )

    def tearDown(self):
        auth.DATABASE_PATH = self.original_database_path
        auth.DATABASE_URL = self.original_database_url
        system.DATABASE_URL = self.original_system_database_url
        self.temporary_directory.cleanup()

    def test_draw_is_disabled_by_default_and_balanced_once_per_week(self):
        wednesday = datetime(2026, 12, 9, 7, 0, tzinfo=LOCAL)
        result = system.run_system_scheduler(wednesday)
        self.assertEqual(result["reason"], "disabled")

        system.set_system_enabled(True)
        result = system.run_system_scheduler(wednesday)
        self.assertEqual(result["created"], len(self.users))
        self.assertEqual(system.run_system_scheduler(wednesday)["created"], 0)

        with auth.get_connection() as connection:
            assignments = connection.execute(
                """
                SELECT usuario_id, data_sorteio, revela_em, prazo_em
                FROM sistema_designacoes WHERE eh_teste = 0
                """
            ).fetchall()

        self.assertEqual(len(assignments), len(self.users))
        self.assertEqual(
            len({assignment["usuario_id"] for assignment in assignments}),
            len(self.users),
        )
        daily_counts = {}
        for assignment in assignments:
            day = assignment["data_sorteio"]
            daily_counts[day] = daily_counts.get(day, 0) + 1
            reveal_at = datetime.fromisoformat(assignment["revela_em"])
            deadline = datetime.fromisoformat(assignment["prazo_em"])
            self.assertGreaterEqual(reveal_at.hour, 8)
            self.assertLess(reveal_at.hour, 12)
            self.assertEqual(deadline.hour, 23)
            self.assertEqual(deadline.minute, 59)

        self.assertEqual(sorted(daily_counts.values()), [2, 3])
        saturday = wednesday + timedelta(days=3)
        self.assertIn(saturday.date().isoformat(), daily_counts)

    def test_all_saved_challenges_are_draw_candidates(self):
        self.assertEqual(system.system_challenge_count(), 2)
        system.set_system_enabled(True)
        result = system.run_system_scheduler(
            datetime(2026, 12, 9, 7, 0, tzinfo=LOCAL)
        )
        self.assertEqual(result["created"], len(self.users))

    def test_two_distinct_confirmations_are_required_for_points(self):
        system.set_system_enabled(True)
        wednesday = datetime(2026, 12, 9, 7, 0, tzinfo=LOCAL)
        system.run_system_scheduler(wednesday)
        system.run_system_scheduler(datetime(2026, 12, 9, 12, 0, tzinfo=LOCAL))

        with auth.get_connection() as connection:
            assignment = connection.execute(
                """
                SELECT id, usuario_id FROM sistema_designacoes
                WHERE eh_teste = 0 ORDER BY id LIMIT 1
                """
            ).fetchone()

        submitted_at = datetime(2026, 12, 9, 13, 0, tzinfo=LOCAL)
        self.assertEqual(
            system.submit_system_completion(
                assignment["id"], assignment["usuario_id"], submitted_at
            ),
            "submitted",
        )
        other_users = [
            user["id"]
            for user in self.users
            if user["id"] != assignment["usuario_id"]
        ]
        self.assertEqual(
            system.confirm_system_proof(
                assignment["id"], assignment["usuario_id"], submitted_at
            ),
            "unavailable",
        )
        self.assertEqual(
            system.confirm_system_proof(assignment["id"], other_users[0], submitted_at),
            "confirmed",
        )
        self.assertEqual(
            system.confirm_system_proof(assignment["id"], other_users[0], submitted_at),
            "already_confirmed",
        )

        ranking_before_final_confirmation = {
            member["id"]: member["pontos"] for member in system.get_system_ranking()
        }
        self.assertEqual(ranking_before_final_confirmation[assignment["usuario_id"]], 0)
        self.assertEqual(
            system.confirm_system_proof(assignment["id"], other_users[1], submitted_at),
            "completed",
        )
        ranking_after_final_confirmation = {
            member["id"]: member["pontos"] for member in system.get_system_ranking()
        }
        self.assertGreater(ranking_after_final_confirmation[assignment["usuario_id"]], 0)

    def test_member_added_after_wednesday_is_assigned_on_saturday(self):
        system.set_system_enabled(True)
        wednesday = datetime(2026, 12, 9, 7, 0, tzinfo=LOCAL)
        system.run_system_scheduler(wednesday)
        auth.create_user(
            "Jogador novo",
            "jogadornovo",
            "novojogador@example.com",
            "senha-segura-123",
        )
        new_user = auth.get_user_by_username("jogadornovo")
        self.assertTrue(
            system.system_schedule_needed(
                datetime(2026, 12, 12, 9, 0, tzinfo=LOCAL)
            )
        )

        result = system.run_system_scheduler(
            datetime(2026, 12, 12, 2, 0, tzinfo=LOCAL)
        )
        self.assertEqual(result["created"], 1)

        with auth.get_connection() as connection:
            assignments = connection.execute(
                """
                SELECT usuario_id, data_sorteio FROM sistema_designacoes
                WHERE eh_teste = 0
                """
            ).fetchall()
        self.assertEqual(len(assignments), len(self.users) + 1)
        self.assertIn(
            (new_user["id"], "2026-12-12"),
            [
                (assignment["usuario_id"], assignment["data_sorteio"])
                for assignment in assignments
            ],
        )


if __name__ == "__main__":
    unittest.main()
