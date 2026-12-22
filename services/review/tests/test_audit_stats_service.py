from review_app.api.v1.audit import stats_service


def _fake_last_actions_fn(entries, candidates):
    return [
        {
            "item_id": "a1",
            "action_validateur": "ACCEPT",
            "validateur": "alice",
            "confiance_llm": 0.95,
        },
        {
            "item_id": "a2",
            "action_validateur": "REJECT",
            "validateur": "alice",
            "confiance_llm": 0.6,
        },
        {
            "item_id": "a3",
            "action_validateur": "ACCEPT",
            "validateur": "bob",
            "confiance_llm": 0.85,
        },
    ]


def _fake_annotate_fn(entries):
    return [
        {"item_id": "a1", "statut": "ACTIVE", "timestamp": "2026-01-01T10:00:00"},
        {"item_id": "a1", "statut": "SUPERSEDED", "timestamp": "2026-01-01T09:00:00"},
        {"item_id": "a2", "statut": "ACTIVE", "timestamp": "2026-01-01T11:00:00"},
    ]


class TestComputeStatistics:
    def test_totals_and_taux_acceptation(self):
        stats = stats_service.compute_statistics(
            [], [], _fake_last_actions_fn, _fake_annotate_fn, 10
        )
        assert stats["total_validations"] == 3
        assert stats["acceptees"] == 2
        assert stats["refusees"] == 1
        assert stats["taux_acceptation"] == round(2 / 3 * 100, 1)

    def test_taux_changement_avis_counts_items_with_multiple_entries(self):
        stats = stats_service.compute_statistics(
            [], [], _fake_last_actions_fn, _fake_annotate_fn, 10
        )
        # a1 has 2 annotated entries (changed mind), a2 has 1 -> 1/3
        assert stats["taux_changement_avis"] == round(1 / 3, 4)

    def test_validations_par_validateur_breakdown(self):
        stats = stats_service.compute_statistics(
            [], [], _fake_last_actions_fn, _fake_annotate_fn, 10
        )
        assert stats["validations_par_validateur"]["alice"]["total"] == 2
        assert stats["validations_par_validateur"]["alice"]["acceptees"] == 1
        assert stats["validations_par_validateur"]["bob"]["acceptees"] == 1

    def test_retention_years_passed_through(self):
        stats = stats_service.compute_statistics(
            [], [], _fake_last_actions_fn, _fake_annotate_fn, 7
        )
        assert stats["retention_years"] == 7

    def test_empty_input_has_zero_rates_not_division_error(self):
        stats = stats_service.compute_statistics([], [], lambda e, c: [], lambda e: [], 10)
        assert stats["total_validations"] == 0
        assert stats["taux_acceptation"] == 0.0
        assert stats["taux_changement_avis"] == 0.0


class TestConfianceChartData:
    def test_buckets_by_confidence_range(self):
        chart = stats_service._confiance_chart_data(_fake_last_actions_fn(None, None))
        bucket_09 = next(b for b in chart if b["label"] == ">= 0.9")
        assert bucket_09["total"] == 1  # only a1 at 0.95


class TestTimelineChartData:
    def test_only_counts_active_entries(self):
        chart = stats_service._timeline_chart_data(_fake_annotate_fn(None))
        total = sum(c["count"] for c in chart)
        assert total == 2  # a1 (active) + a2 (active), not a1's superseded entry
