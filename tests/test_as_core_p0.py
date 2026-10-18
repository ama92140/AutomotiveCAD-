# -*- coding: utf-8 -*-
"""AdvancedSurface P0 core (tolerance, diagnostics, journal, naming, operator, build, replace).

Pure Python: no FreeCAD required. Values checked against the CATIA CGM
(see CAHIER_DES_CHARGES section 2).
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
for extra in (str(REPO_ROOT / "AdvancedSurface"),):
    if extra not in sys.path:
        sys.path.insert(0, extra)

from advanced_surface_core import config, naming, persist  # noqa: E402
from advanced_surface_core.build import run_build  # noqa: E402
from advanced_surface_core.diagnostic import (  # noqa: E402
    AsInputError, AsInternalError, Diagnostic, DiagnosticCollector, Severity,
)
from advanced_surface_core.journal import Journal, Kind, ProcReport  # noqa: E402
from advanced_surface_core.op_base import (  # noqa: E402
    RC_ERROR, RC_INVALID_INPUT, RC_OK, Operator, TopData,
)
from advanced_surface_core.replace import LinkAccess, replace_input  # noqa: E402
from advanced_surface_core.tolerance import Tolerance, default_tolerance  # noqa: E402


# --------------------------------------------------------------------- tolerance
class TestTolerance:
    def test_default_values_match_cgm(self):
        t = default_tolerance()
        assert t.scale == 1.0
        assert t.resolution_length == pytest.approx(1e-3)
        assert t.large_resolution_length == pytest.approx(0.1)
        assert t.resolution_angle == pytest.approx(math.radians(0.5))
        assert t.resolution_angle == pytest.approx(0.0087266463, rel=1e-6)
        assert t.large_resolution_angle == pytest.approx(0.04)
        assert math.degrees(t.large_resolution_angle) == pytest.approx(2.2918, rel=1e-3)
        assert t.eps_length == pytest.approx(1e-12)
        assert t.eps_length_fine == pytest.approx(1e-15)
        assert t.eps_relative == 1e-12 and t.eps_relative_fine == 1e-15
        assert t.large_eps_length == pytest.approx(1e-6)
        assert t.infinite == 1e38
        assert t.model_size == pytest.approx(1e6)
        assert t.model_infinite == pytest.approx(1e7)

    def test_scale_rescales_lengths_not_angles(self):
        t = Tolerance(25.4)
        assert t.resolution_length == pytest.approx(25.4e-3)
        assert t.eps_length == pytest.approx(25.4e-12)
        assert t.resolution_angle == default_tolerance().resolution_angle
        # CGM quirk: model size is 1e5*scale when scale != 1
        assert t.model_size == pytest.approx(1e5 * 25.4)
        assert t.model_infinite == pytest.approx(10 * t.model_size)

    def test_derived_squares_and_roots(self):
        t = Tolerance(4.0)
        assert t.square_scale == 16.0 and t.sqrt_scale == 2.0
        assert t.square_resolution_length == pytest.approx(t.resolution_length ** 2)
        assert t.sqrt_resolution_length == pytest.approx(math.sqrt(t.resolution_length))

    @pytest.mark.parametrize("bad", [0.0, -1.0, float("nan"), float("inf")])
    def test_invalid_scale_rejected(self, bad):
        with pytest.raises(ValueError):
            Tolerance(bad)

    def test_points_coincide(self):
        t = default_tolerance()
        assert t.points_coincide((0, 0, 0), (0.0009, 0, 0))
        assert not t.points_coincide((0, 0, 0), (0.002, 0, 0))
        assert t.points_coincide(SimpleNamespace(x=1, y=1, z=1), (1, 1, 1))

    def test_parallel_within_half_degree(self):
        t = default_tolerance()
        assert t.are_parallel((1, 0, 0), (math.cos(math.radians(0.4)), math.sin(math.radians(0.4)), 0))
        assert not t.are_parallel((1, 0, 0), (math.cos(math.radians(0.6)), math.sin(math.radians(0.6)), 0))
        assert t.are_parallel((1, 0, 0), (-1, 0, 0))           # either sense
        assert not t.are_parallel((0, 0, 0), (1, 0, 0))         # null vector is never parallel

    def test_normals_tangent_threshold_is_point_one_degree(self):
        t = default_tolerance()
        assert t.normals_tangent((0, 0, 1), (math.sin(math.radians(0.05)), 0, math.cos(math.radians(0.05))))
        assert not t.normals_tangent((0, 0, 1), (math.sin(math.radians(0.2)), 0, math.cos(math.radians(0.2))))
        assert t.normals_tangent((0, 0, 1), (0, 0, -1))         # antiparallel normals


# --------------------------------------------------------------------- diagnostics
class TestDiagnostics:
    def test_known_code_has_french_message(self):
        d = Diagnostic("GSMMODELINPUT_ERR_8100")
        assert "Simplification" in d.message_fr

    def test_roundtrip_json(self):
        col = DiagnosticCollector()
        col.error("AS_INPUT_MISSING", location="Loft", elements=["a:1:b:0"], data={"n": 2})
        col.warning("AS_ELEMENT_AMBIGUOUS")
        back = DiagnosticCollector.from_json(col.to_json())
        assert len(back) == 2 and back.has_errors
        assert back.items[0].elements == ["a:1:b:0"] and back.items[0].data == {"n": 2}
        assert back.items[1].severity is Severity.WARNING

    def test_from_garbage_json_is_empty(self):
        assert len(DiagnosticCollector.from_json("{not json")) == 0

    def test_errors_carry_diagnostic(self):
        e = AsInputError("GSMMODELINPUT_ERR_2300", location="Near.cpp:10")
        assert e.diagnostic.code == "GSMMODELINPUT_ERR_2300" and e.diagnostic.location == "Near.cpp:10"
        assert isinstance(AsInternalError("X"), Exception)


# --------------------------------------------------------------------- journal
class TestJournal:
    def test_ids_are_deterministic_and_unique(self):
        j1, j2 = Journal("F1"), Journal("F1")
        a = [j1.ids.next(0, "face") for _ in range(3)]
        b = [j2.ids.next(0, "face") for _ in range(3)]
        assert a == b == ["F1:0:face:0", "F1:0:face:1", "F1:0:face:2"]
        assert j1.ids.next(1, "face") == "F1:1:face:0"

    def test_bad_uid_or_role_rejected(self):
        with pytest.raises(ValueError):
            Journal("a:b")
        with pytest.raises(ValueError):
            Journal("a").ids.next(0, "x:y")

    def test_report_chain_and_split(self):
        j = Journal("F")
        op = j.begin_op("Trim")
        j.report_creation(op, ["F:0:face:0"])
        j.report_modification(op, ["F:0:face:0"], ["F:0:piece:0", "F:0:piece:1"])   # split
        j.report_modification(op, ["F:0:piece:1"], ["F:0:piece:1b"])
        j.report_deletion(op, ["F:0:piece:0"])
        r = j.report()
        assert r.descendants("F:0:face:0") == ["F:0:piece:1b"]       # piece:0 deleted, piece:1 -> piece:1b
        assert r.successors("F:0:face:0") == ["F:0:piece:0", "F:0:piece:1"]
        assert r.predecessors("F:0:piece:1b") == ["F:0:piece:1"]
        assert r.is_deleted("F:0:piece:0") is True
        assert r.is_deleted("F:0:piece:1") is False                  # modified into piece:1b, not deleted
        assert "F:0:face:0" in r.created

    def test_pure_deletion(self):
        j = Journal("F")
        j.report_deletion("Join", ["F:0:e:0"])
        assert j.report().is_deleted("F:0:e:0")

    def test_modification_requires_both_sides(self):
        with pytest.raises(ValueError):
            Journal("F").report_modification("op", [], ["x"])

    def test_json_roundtrip_preserves_report(self):
        j = Journal("F")
        j.report_modification("Join", ["a"], ["b"])
        j.report_keeping("Join", ["c"])
        back = Journal.from_json(j.to_json())
        assert back.report().successors("a") == ["b"] and "c" in back.report().kept
        assert [e.kind for e in back.entries] == [Kind.MODIFIED, Kind.KEPT]

    def test_unknown_op_index(self):
        with pytest.raises(IndexError):
            Journal("F").report_creation(5, ["x"])


# --------------------------------------------------------------------- naming
def _info(i, kind="face", p=(0, 0, 0)):
    return naming.ElementInfo(i, kind, p)


class TestNaming:
    def test_exact(self):
        r = naming.resolve(naming.Reference("F:0:face:0", "face"), [_info("F:0:face:0")])
        assert r.status is naming.Status.EXACT and r.ok

    def test_forwarded_through_report(self):
        j = Journal("F")
        j.report_modification("Join", ["F:0:face:0"], ["F:1:face:0"])
        r = naming.resolve(naming.Reference("F:0:face:0", "face"), [_info("F:1:face:0")], j.report())
        assert r.status is naming.Status.FORWARDED and r.as_id == "F:1:face:0"

    def test_split_disambiguated_by_reference_point(self):
        j = Journal("F")
        j.report_modification("Split", ["F:0:e:0"], ["F:1:e:0", "F:1:e:1"])
        alive = [_info("F:1:e:0", "edge", (0, 0, 0)), _info("F:1:e:1", "edge", (10, 0, 0))]
        ref = naming.Reference("F:0:e:0", "edge", (9.9, 0, 0))
        r = naming.resolve(ref, alive, j.report())
        assert r.status is naming.Status.DISAMBIGUATED and r.as_id == "F:1:e:1"

    def test_split_ambiguous_when_equidistant(self):
        j = Journal("F")
        j.report_modification("Split", ["F:0:e:0"], ["F:1:e:0", "F:1:e:1"])
        alive = [_info("F:1:e:0", "edge", (-1, 0, 0)), _info("F:1:e:1", "edge", (1, 0, 0))]
        r = naming.resolve(naming.Reference("F:0:e:0", "edge", (0, 0, 0)), alive, j.report())
        assert r.status is naming.Status.AMBIGUOUS and not r.ok
        assert r.diagnostic.code == "AS_ELEMENT_AMBIGUOUS"

    def test_deleted_is_lost(self):
        j = Journal("F")
        j.report_deletion("Trim", ["F:0:f:0"])
        r = naming.resolve(naming.Reference("F:0:f:0", "face"), [_info("F:1:f:0")], j.report())
        assert r.status is naming.Status.LOST and r.diagnostic.code == "AS_ELEMENT_LOST"

    def test_proximity_fallback_within_large_resolution(self):
        ref = naming.Reference("old", "face", (1.0, 1.0, 1.0))
        near = [_info("new1", "face", (1.0, 1.0, 1.05)), _info("new2", "face", (50, 0, 0))]
        r = naming.resolve(ref, near)
        assert r.status is naming.Status.PROXIMITY and r.as_id == "new1"

    def test_proximity_too_far_is_lost(self):
        ref = naming.Reference("old", "face", (0, 0, 0))
        r = naming.resolve(ref, [_info("x", "face", (5, 0, 0))])
        assert r.status is naming.Status.LOST

    def test_kind_mismatch_not_matched(self):
        ref = naming.Reference("old", "face", (0, 0, 0))
        assert naming.resolve(ref, [_info("x", "edge", (0, 0, 0))]).status is naming.Status.LOST

    def test_reference_roundtrip(self):
        ref = naming.Reference("a:1:b:2", "edge", (1.0, 2.0, 3.0))
        assert naming.Reference.from_dict(ref.to_dict()) == ref


# --------------------------------------------------------------------- operator
class _Ok(Operator):
    name = "Ok"

    def _run(self):
        self.topdata.journal.report_creation(self._op_index, ["x"])
        self._result = "shape"


class _BadInput(Operator):
    name = "BadInput"

    def _run(self):
        raise AsInputError("GSMMODELINPUT_ERR_2300", location="t")


class _Boom(Operator):
    name = "Boom"

    def _run(self):
        raise ZeroDivisionError("x")


class _Internal(Operator):
    name = "Internal"

    def _run(self):
        raise AsInternalError("GSMMODELINTERNAL_ERR_2800")


class TestOperator:
    def test_return_codes(self):
        for cls, rc in ((_Ok, RC_OK), (_BadInput, RC_INVALID_INPUT), (_Boom, RC_ERROR), (_Internal, RC_ERROR)):
            td = TopData()
            op = cls(td)
            assert op.run() == rc, cls.__name__
        assert (RC_OK, RC_INVALID_INPUT, RC_ERROR) == (0, 200, 300)

    def test_result_and_journal(self):
        td = TopData()
        op = _Ok(td)
        assert op.run() == RC_OK and op.result() == "shape"
        assert [e.kind for e in td.journal.entries] == [Kind.CREATED]

    def test_failed_run_has_no_result_and_a_diagnostic(self):
        td = TopData()
        op = _BadInput(td)
        op.run()
        assert op.result() is None
        assert td.diagnostics.items[0].code == "GSMMODELINPUT_ERR_2300"

    def test_unexpected_exception_converted(self):
        td = TopData()
        _Boom(td).run()
        d = td.diagnostics.items[0]
        assert d.code == "GSMMODELINTERNAL_ERR_900" and d.data["exception"] == "ZeroDivisionError"

    def test_second_run_is_an_error(self):
        td = TopData()
        op = _Ok(td)
        op.run()
        assert op.run() == RC_ERROR
        assert td.diagnostics.items[-1].code == "TopOpIntHybOpInvalidRunManagement_ERR_7551"

    def test_result_before_run_raises(self):
        with pytest.raises(RuntimeError):
            _Ok(TopData()).result()

    def test_interrupt_and_progress(self):
        seen = []
        td = TopData(progress=lambda f, s: seen.append((f, s)), interrupt=lambda: True)
        td.report_progress(1.7, "x")
        assert seen == [(1.0, "x")]
        with pytest.raises(AsInternalError):
            td.check_interrupt()

    def test_temporaries_removed_in_reverse_order_and_never_raise(self):
        order = []
        td = TopData()
        td.register_temporary(lambda: order.append(1))
        td.register_temporary(lambda: (_ for _ in ()).throw(RuntimeError("cleanup failed")))
        td.register_temporary(lambda: order.append(3))
        td.discard_temporaries()
        assert order == [3, 1]


# --------------------------------------------------------------------- build frame
class _Tx:
    def __init__(self):
        self.events = []

    def __call__(self):
        outer = self

        class _C:
            def __enter__(s):
                outer.events.append("begin")

            def __exit__(s, et, ev, tb):
                outer.events.append("abort" if et else "commit")
                return False
        return _C()


def _feature(**kw):
    return SimpleNamespace(Name="Loft1", **kw)


class TestBuild:
    def test_success_path(self):
        tx = _Tx()
        f = _feature(AlgoLevel=0)

        def compute(spec, td):
            op = _Ok(td)
            assert op.run() == RC_OK
            return op.result()

        out = run_build(f, lambda feat: {"n": 2}, compute, transaction=tx)
        assert out.success and out.shape == "shape" and not out.inactive
        assert out.algo_level == config.CURRENT_ALGO_LEVEL      # invalid stored level -> current
        assert out.proc_report is not None and "x" in out.proc_report.created
        assert tx.events == ["begin", "commit"]

    def test_stored_algo_level_is_kept(self, monkeypatch):
        monkeypatch.setattr(config, "CURRENT_ALGO_LEVEL", 3)
        assert config.resolve_algo_level(2) == 2
        assert config.resolve_algo_level(9) == 3
        assert config.resolve_algo_level(None) == 3

    def test_inactive_feature_is_not_an_error_and_skips_compute(self):
        called = []
        out = run_build(_feature(Active=False), lambda f: 1, lambda s, t: called.append(1))
        assert out.success and out.inactive and out.shape is None and not called

    def test_input_error_aborts_transaction_and_cleans(self):
        tx = _Tx()
        cleaned = []

        def compute(spec, td):
            td.register_temporary(lambda: cleaned.append("tmp"))
            raise AsInputError("AS_INPUT_MISSING", location="Loft1")

        out = run_build(_feature(), lambda f: 1, compute, transaction=tx)
        assert not out.success and out.shape is None and out.proc_report is None
        assert out.errors[0].code == "AS_INPUT_MISSING"
        assert cleaned == ["tmp"] and tx.events == ["begin", "abort"]

    def test_read_inputs_error(self):
        def bad(_f):
            raise AsInputError("AS_INPUT_INVALID")
        out = run_build(_feature(), bad, lambda s, t: "never")
        assert not out.success and out.errors[0].code == "AS_INPUT_INVALID"

    def test_unexpected_exception_does_not_leak(self):
        out = run_build(_feature(), lambda f: 1, lambda s, t: 1 / 0)
        assert not out.success and out.errors[0].code == "GSMMODELINTERNAL_ERR_900"

    def test_none_result_is_internal_error(self):
        out = run_build(_feature(), lambda f: 1, lambda s, t: None)
        assert not out.success and out.errors[0].code == "GSMMODELINTERNAL_ERR_2800"

    def test_invalid_result_rejected(self):
        out = run_build(_feature(), lambda f: 1, lambda s, t: "bad", is_valid_result=lambda s: s != "bad")
        assert not out.success and out.errors[0].code == "AS_RESULT_INVALID" and out.shape is None

    def test_failing_transaction_is_reported(self):
        def broken():
            raise RuntimeError("cannot open transaction")
        out = run_build(_feature(), lambda f: 1, lambda s, t: "x", transaction=broken)
        assert not out.success and out.errors[0].code == "GSMMODELINTERNAL_ERR_900"

    def test_feature_uid_with_colon_is_sanitised(self):
        out = run_build(SimpleNamespace(Name="a:b"), lambda f: 1, lambda s, t: "x")
        assert out.success and out.journal.feature_uid == "a_b"

    def test_persist_outcome_on_double(self):
        f = _feature()
        out = run_build(f, lambda x: 1, lambda s, t: _ok_and_error(t))
        persist.persist_outcome(f, out)
        assert f.AsAlgoLevel == out.algo_level
        assert persist.load_diagnostics(f).items[0].severity is Severity.WARNING
        assert persist.load_journal(f).entries[0].kind is Kind.CREATED


def _ok_and_error(td):
    op = _Ok(td)
    op.run()
    td.diagnostics.warning("AS_ELEMENT_AMBIGUOUS")
    return op.result()


# --------------------------------------------------------------------- replace
class _Links(LinkAccess):
    def __init__(self, data, fail_on=None, persistent=False):
        self.data, self.fail_on, self.persistent, self.log = data, fail_on, persistent, []

    def names(self):
        return list(self.data)

    def get(self, name):
        return self.data[name]

    def set(self, name, value):
        self.log.append((name, value))
        if self.fail_on == name and value not in (None, []):
            if not self.persistent:
                self.fail_on = None            # fail once, then work (so rollback can restore)
            raise RuntimeError("cannot set " + name)
        self.data[name] = value


class TestReplace:
    def test_replaces_single_list_and_sub(self):
        old, new, other = object(), object(), object()
        links = _Links({"Curve": old, "Sections": [other, old], "Support": (old, ["Face1"]),
                        "Unrelated": other, "Empty": None})
        rep = replace_input(links, old, new)
        assert rep.count == 3 and not rep.rolled_back
        assert links.data["Curve"] is new
        assert links.data["Sections"][0] is other and links.data["Sections"][1] is new
        assert links.data["Support"] == (new, ["Face1"])
        assert links.data["Unrelated"] is other

    def test_links_nulled_before_new_assigned(self):
        old, new = object(), object()
        links = _Links({"A": old, "B": [old]})
        replace_input(links, old, new)
        nulls = [i for i, (n, v) in enumerate(links.log) if v in (None, [])]
        assigns = [i for i, (n, v) in enumerate(links.log) if v not in (None, [])]
        assert max(nulls) < min(assigns)

    def test_atomic_rollback(self):
        old, new = object(), object()
        links = _Links({"A": old, "B": [old], "C": old}, fail_on="B")
        rep = replace_input(links, old, new)
        assert rep.rolled_back and rep.count == 0 and "cannot set B" in rep.error
        assert links.data["A"] is old and links.data["C"] is old and links.data["B"] == [old]

    def test_rollback_reports_attributes_that_cannot_be_restored(self):
        old, new = object(), object()
        links = _Links({"A": old, "B": [old]}, fail_on="B", persistent=True)
        rep = replace_input(links, old, new)
        assert rep.rolled_back and rep.restore_failed == ["B"]

    def test_no_reference_is_a_noop(self):
        links = _Links({"A": object()})
        rep = replace_input(links, object(), object())
        assert rep.count == 0 and not rep.rolled_back and not links.log

    def test_new_none_rejected(self):
        rep = replace_input(_Links({"A": 1}), 1, None)
        assert rep.error and rep.count == 0

    def test_skip_and_orientation_hook(self):
        old, new = object(), object()
        links = _Links({"Guide": old, "GuideOrientation": old, "Keep": old})
        seen = []
        rep = replace_input(links, old, new, orientation_hook=lambda n, v: seen.append(n), skip=["Keep"])
        assert rep.skipped == ["Keep"] and links.data["Keep"] is old
        assert seen == ["GuideOrientation"]
