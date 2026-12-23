import json
from unittest.mock import MagicMock, patch

import pytest

from app.app import BackEnd


def test_save_json_writes_valid_json_atomically(tmp_path):
    with patch("app.app.AirQualityRepository"):
        backend = BackEnd(data_dir=tmp_path)

    payload = {"LUBELSKIE": [{"station_id": 1, "station_name": "Łódź / Lublin"}]}
    backend.save_json(payload)

    assert backend.data_file.exists()
    assert not backend.data_file.with_name(f".{backend.data_file.name}.tmp").exists()
    loaded = json.loads(backend.data_file.read_text(encoding="utf-8"))
    assert loaded == payload


def test_backend_run_success_with_mocked_dependencies(tmp_path, sample_clean_data):
    with patch("app.app.AirQualityRepository") as mock_repo_cls:
        repo = MagicMock()
        mock_repo_cls.return_value = repo

        backend = BackEnd(data_dir=tmp_path)
        backend.parser.fetch_all = MagicMock(return_value={"LUBELSKIE": []})
        backend.parser.timings = {"stations_time": 0.1, "sensors_time": 0.2}
        backend.normalizer.clean = MagicMock(return_value=sample_clean_data)
        summary = {"avg_poland_pm10": 25.0}
        backend.analyzer.analyze = MagicMock(return_value=summary)

        result = backend.run()

        assert result["successful"] is True
        assert result["stations_count"] == 2
        assert result["summary"] == summary
        assert backend.data_file.exists()
        repo.save_run.assert_called_once()
        kwargs = repo.save_run.call_args.kwargs
        assert kwargs["successful"] is True
        assert kwargs["stations_count"] == 2
        assert kwargs["summary_data"] == summary


def test_backend_run_preserves_original_exception_when_save_run_fails(tmp_path):
    with patch("app.app.AirQualityRepository") as mock_repo_cls:
        repo = MagicMock()
        repo.save_run.side_effect = RuntimeError("db write failed")
        mock_repo_cls.return_value = repo

        backend = BackEnd(data_dir=tmp_path)
        backend.parser.fetch_all = MagicMock(side_effect=ValueError("parse boom"))

        with pytest.raises(ValueError, match="parse boom"):
            backend.run()

        repo.save_run.assert_called_once()
