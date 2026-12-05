from django.test import SimpleTestCase
from django.urls import reverse

from .services import (
    get_custom_region_scenario_result,
    get_filter_options,
    get_region_comparison,
    get_region_scenario_result,
    load_scenario_data,
)


class AgroScenarioTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.df = load_scenario_data()
        cls.region = "Ростовская область"
        cls.year = 2024

        if cls.region not in cls.df["region"].values:
            raise AssertionError("Тестовый регион отсутствует в данных.")

    def get_custom_result(self, shares=None):
        if shares is None:
            shares = {
                "wheat": 55,
                "sunflower": 35,
                "rapeseed": 40,
            }

        return get_custom_region_scenario_result(
            self.df,
            self.region,
            self.year,
            shares,
        )

    def test_custom_scenario_calculates_removal(self):
        """Проверяем расчёт по пользовательским коэффициентам."""

        result = self.get_custom_result()

        expected = 0

        for crop in result["crops"]:
            if crop["code"] == "soy":
                continue

            share = {
                "wheat": 55,
                "sunflower": 35,
                "rapeseed": 40,
            }[crop["code"]]

            expected += crop["potential"] * share / 100

        self.assertAlmostEqual(
            result["removed_subtotal"],
            expected,
            places=6,
        )

    def test_mass_balance(self):
        """Изъятая масса и остаток должны равняться потенциалу."""

        result = self.get_custom_result()

        self.assertAlmostEqual(
            result["removed_subtotal"] + result["retained_subtotal"],
            result["potential_subtotal"],
            places=6,
        )

    def test_soy_is_not_in_custom_scenario_total(self):
        """Соя отображается отдельно без установленного коэффициента."""

        result = self.get_custom_result()

        soy = next(
            crop for crop in result["crops"]
            if crop["code"] == "soy"
        )

        self.assertIsNotNone(soy["potential"])
        self.assertIsNone(soy["removed"])
        self.assertIsNone(soy["retained"])
        self.assertEqual(
            soy["status_code"],
            "coefficient_not_established",
        )
        self.assertEqual(result["excluded_crops"], ["Соя"])
        self.assertEqual(result["complete_count"], 3)
        self.assertAlmostEqual(result["complete_pct"], 75)

    def test_standard_scenarios(self):
        """Проверяем все четыре готовых сценария и баланс массы."""

        expected_counts = {
            "no_removal": 4,
            "low": 3,
            "reference": 3,
            "upper": 3,
        }

        for scenario_id, expected_count in expected_counts.items():
            with self.subTest(scenario=scenario_id):
                result = get_region_scenario_result(
                    self.df,
                    self.region,
                    self.year,
                    scenario_id,
                )

                self.assertEqual(
                    result["complete_count"],
                    expected_count,
                )

                self.assertAlmostEqual(
                    result["removed_subtotal"]
                    + result["retained_subtotal"],
                    result["potential_subtotal"],
                    places=6,
                )

    def test_custom_scenario_changes_when_parameters_change(self):
        """Изменение коэффициентов должно менять результат."""

        first = self.get_custom_result({
            "wheat": 40,
            "sunflower": 50,
            "rapeseed": 50,
        })

        second = self.get_custom_result({
            "wheat": 55,
            "sunflower": 35,
            "rapeseed": 40,
        })

        self.assertNotEqual(
            first["removed_subtotal"],
            second["removed_subtotal"],
        )

    def test_custom_scenario_is_available_in_filters(self):
        """Пользовательский сценарий присутствует в списке выбора."""

        options = get_filter_options(self.df)

        scenario_ids = [
            scenario["id"]
            for scenario in options["scenarios"]
        ]

        self.assertIn("custom", scenario_ids)

    def test_dashboard_accepts_custom_parameters(self):
        """Проверяем передачу коэффициентов через веб-форму."""

        response = self.client.get(
            reverse("dashboard:index"),
            {
                "region": self.region,
                "year": self.year,
                "scenario": "custom",
                "wheat_share": "55",
                "sunflower_share": "35",
                "rapeseed_share": "40",
            },
        )

        self.assertEqual(response.status_code, 200)

        result = response.context["result"]

        self.assertAlmostEqual(
            result["removed_subtotal"],
            self.get_custom_result()["removed_subtotal"],
            places=6,
        )

    def test_dashboard_rejects_out_of_range_parameter(self):
        """Недопустимый коэффициент не должен попасть в расчёт."""

        response = self.client.get(
            reverse("dashboard:index"),
            {
                "region": self.region,
                "year": self.year,
                "scenario": "custom",
                "wheat_share": "99",
                "sunflower_share": "35",
                "rapeseed_share": "40",
            },
        )

        self.assertEqual(response.status_code, 200)

        self.assertIsNotNone(
            response.context["parameter_error"]
        )

        self.assertEqual(
            response.context["custom_shares"]["wheat"],
            40,
        )

    def test_export_csv_contains_all_four_crops(self):
        """Экспорт включает четыре культуры и статус сои."""

        import csv
        import io

        response = self.client.get(
            reverse("dashboard:export_csv"),
            {
                "region": self.region,
                "year": self.year,
                "scenario": "reference",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            response["Content-Type"].startswith("text/csv")
        )

        content = response.content.decode("utf-8-sig")
        rows = list(csv.DictReader(
            io.StringIO(content),
            delimiter=";",
        ))

        self.assertEqual(len(rows), 4)

        soy = next(row for row in rows if row["Культура"] == "Соя")

        self.assertEqual(
            soy["Статус расчёта"],
            "Коэффициент не установлен",
        )
        self.assertEqual(
            soy["Условно изымаемая масса, тыс. тонн"],
            "",
        )

    def test_export_csv_uses_custom_parameters(self):
        """В пользовательскую выгрузку попадают введённые коэффициенты."""

        import csv
        import io

        response = self.client.get(
            reverse("dashboard:export_csv"),
            {
                "region": self.region,
                "year": self.year,
                "scenario": "custom",
                "wheat_share": "55",
                "sunflower_share": "35",
                "rapeseed_share": "40",
            },
        )

        self.assertEqual(response.status_code, 200)

        content = response.content.decode("utf-8-sig")
        rows = list(csv.DictReader(
            io.StringIO(content),
            delimiter=";",
        ))

        wheat = next(row for row in rows if row["Культура"] == "Пшеница")
        sunflower = next(
            row for row in rows
            if row["Культура"] == "Подсолнечник"
        )
        rapeseed = next(row for row in rows if row["Культура"] == "Рапс")

        self.assertEqual(wheat["Доля изъятия, %"], "55.0")
        self.assertEqual(sunflower["Доля изъятия, %"], "35.0")
        self.assertEqual(rapeseed["Доля изъятия, %"], "40.0")
        self.assertEqual(wheat["Источник коэффициента"], "USER_ASSUMPTION")

    def test_export_csv_rejects_invalid_custom_parameter(self):
        """Экспорт не выполняется при коэффициенте вне диапазона."""

        response = self.client.get(
            reverse("dashboard:export_csv"),
            {
                "region": self.region,
                "year": self.year,
                "scenario": "custom",
                "wheat_share": "99",
                "sunflower_share": "35",
                "rapeseed_share": "40",
            },
        )

        self.assertEqual(response.status_code, 400)


    def test_region_comparison_calculates_potential_difference(self):
        """Проверяем разницу потенциала двух регионов."""

        result = get_region_comparison(
            "Ростовская область",
            "Краснодарский край",
        )

        self.assertAlmostEqual(
            result["potential_difference"],
            748.248138,
            places=2,
        )
        self.assertEqual(
            result["potential_leader"],
            "Ростовская область",
        )

    def test_region_comparison_checks_clusters_and_crop_shares(self):
        """Проверяем кластеры и структуру культур."""

        result = get_region_comparison(
            "Ростовская область",
            "Краснодарский край",
        )

        self.assertEqual(result["region_a"]["cluster"], 2)
        self.assertEqual(result["region_b"]["cluster"], 2)

        self.assertEqual(len(result["crop_comparisons"]), 4)

        for region in [result["region_a"], result["region_b"]]:
            total_share = sum(
                crop["share"] for crop in region["crops"]
            )
            self.assertAlmostEqual(total_share, 100, places=6)

    def test_region_comparison_rejects_same_region(self):
        """Нельзя сравнивать регион с самим собой."""

        with self.assertRaises(ValueError):
            get_region_comparison(
                "Ростовская область",
                "Ростовская область",
            )

    def test_region_comparison_is_displayed_on_dashboard(self):
        """Проверяем передачу сравнения в шаблон Django."""

        response = self.client.get(
            reverse("dashboard:index"),
            {
                "compare": "1",
                "compare_a": "Ростовская область",
                "compare_b": "Краснодарский край",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertIsNotNone(
            response.context["region_comparison"]
        )

    def test_region_comparison_detects_different_clusters(self):
        """Проверяем сравнение регионов из разных кластеров."""

        result = get_region_comparison(
            "Ростовская область",
            "Амурская область",
        )

        self.assertEqual(result["region_a"]["cluster"], 2)
        self.assertEqual(result["region_b"]["cluster"], 3)

        soy = next(
            crop for crop in result["crop_comparisons"]
            if crop["name"] == "Соя"
        )

        self.assertAlmostEqual(
            soy["share_difference"],
            90.58,
            places=2,
        )

        self.assertIn(
            "разным кластерам",
            result["cluster_message"],
        )
