import pandas as pd
from study import REPORT, chunks

def test_raw_chunk_quality_and_location():
    sample = next(chunks("202404"))
    assert sample.ride_id.is_unique
    assert sample.start_station_id.notna().all()
    assert sample.started_at.dt.month.eq(4).all()
    assert (sample.ended_at > sample.started_at).all()

def test_heldout_dashboard_has_twelve_complete_station_series():
    counts = pd.read_csv(REPORT / "daily.csv")
    assert counts.station.nunique() == 12
    assert counts.groupby("station").size().eq(30).all()
    assert counts.time.min() == "2024-06-01"
    assert counts[["observed","poisson","lag168"]].ge(0).all().all()
