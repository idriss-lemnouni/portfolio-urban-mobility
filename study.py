"""Forecast hourly dock departures at established Capital Bikeshare stations."""

from collections import Counter
from zipfile import ZipFile

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits

from study_support import REPORT, figure, report, save, snapshot, timed_load


SOURCE = "Source: Capital Bikeshare trip records, April–June 2024. Time is the source station clock."
MONTHS = ("202404", "202405", "202406")
FIELDS = ["hour", "weekday", "station_code", "lag24", "lag168", "weekly_hour_mean"]


def chunks(month):
    with ZipFile(snapshot(f"{month}.zip")) as archive:
        member = next(name for name in archive.namelist() if name.endswith(".csv") and "/" not in name)
        for raw in pd.read_csv(archive.open(member), chunksize=75_000, dtype={"start_station_id": str},
                               usecols=["ride_id", "started_at", "ended_at", "start_station_id", "start_station_name",
                                        "start_lat", "start_lng", "member_casual"]):
            raw["started_at"] = pd.to_datetime(raw.started_at, format="mixed", errors="coerce")
            raw["ended_at"] = pd.to_datetime(raw.ended_at, format="mixed", errors="coerce")
            duration = (raw.ended_at - raw.started_at).dt.total_seconds()
            valid = (raw.start_station_id.notna() & raw.start_station_name.notna() & duration.between(60, 21600)
                     & raw.started_at.dt.strftime("%Y%m").eq(month))
            yield raw[valid].drop_duplicates("ride_id")


def load():
    ranking, active = Counter(), {}
    for part in chunks("202404"):
        ranking.update(part.start_station_id)
        for key, rows in part.groupby("start_station_id"):
            active.setdefault(key, set()).update(rows.started_at.dt.date.unique())
    keep = [code for code, _ in ranking.most_common() if len(active[code]) >= 27][:12]
    if len(keep) != 12:
        raise ValueError("April data do not cover twelve active stations.")
    history, names, seen = [], {}, set()
    for month in MONTHS:
        for raw in chunks(month):
            part = raw[raw.start_station_id.isin(keep) & ~raw.ride_id.isin(seen)].copy()
            seen.update(part.ride_id)
            part["time"] = part.started_at.dt.floor("h")
            part["member"] = part.member_casual.eq("member").astype("int64")
            for station, group in part.groupby("start_station_id"):
                if station not in names:
                    names[station] = (group.start_station_name.mode().iloc[0],
                                      group.start_lat.median(), group.start_lng.median())
            history.append(part.groupby(["start_station_id", "time"]).agg(
                observed=("ride_id", "size"), member=("member", "sum"),
            ))
    hourly = pd.concat(history).groupby(level=[0, 1]).sum()
    t = pd.date_range("2024-04-01", "2024-07-01", inclusive="left", freq="h")
    index = pd.MultiIndex.from_product([sorted(keep), t], names=["station_id", "time"])
    out = hourly.reindex(index, fill_value=0).reset_index()
    geographic = pd.DataFrame.from_dict(names, orient="index", columns=["station", "latitude", "longitude"])
    return out.merge(geographic, left_on="station_id", right_index=True, validate="many_to_one")


def predict(data):
    frame = data.sort_values(["station_id", "time"]).copy()
    frame["hour"] = frame.time.dt.hour
    frame["weekday"] = frame.time.dt.dayofweek
    frame["station_code"] = pd.Categorical(frame.station_id).codes
    group = frame.groupby("station_id")["observed"]
    frame["lag24"] = group.shift(24)
    frame["lag168"] = group.shift(168)
    frame["weekly_hour_mean"] = pd.concat([group.shift(day * 24) for day in range(1, 8)], axis=1).mean(axis=1, skipna=False)
    frame = frame.dropna()
    train = frame[frame.time.lt("2024-06-01")]
    test = frame[frame.time.ge("2024-06-01")].copy()
    booster = HistGradientBoostingRegressor(loss="poisson", max_leaf_nodes=20, max_iter=110,
                                             min_samples_leaf=35, l2_regularization=4, random_state=14)
    booster.fit(train[FIELDS], train.observed)
    test["poisson"] = booster.predict(test[FIELDS]).clip(min=0)
    historical = train.groupby(["station_id", "weekday", "hour"])["observed"].mean()
    test["weekday_profile"] = pd.MultiIndex.from_frame(test[["station_id", "weekday", "hour"]]).map(historical)
    scores = {label: float((test[c] - test.observed).abs().mean()) for label, c in
              [("Weekly naive", "lag168"), ("Weekday profile", "weekday_profile"), ("Poisson boosting", "poisson")]}
    return train, test, scores


def run():
    data = timed_load(load)
    train, test, scores = predict(data)
    test["poisson_error"] = (test.poisson - test.observed).abs()
    test["naive_error"] = (test.lag168 - test.observed).abs()
    grouped = test.groupby("station").agg(rides=("observed", "sum"), latitude=("latitude", "first"),
                                           longitude=("longitude", "first"), member_rides=("member", "sum"))
    grouped["member_share"] = grouped.member_rides / grouped.rides
    fig, ax = figure("Held-out trip starts at the twelve selected stations", "Longitude (degrees)", "Latitude (degrees)")
    marks = ax.scatter(grouped.longitude, grouped.latitude, c=grouped.rides, cmap="YlGnBu", s=80, edgecolors="#264548")
    fig.colorbar(marks, ax=ax, label="Valid June departures")
    save(fig, "departure-geography", SOURCE)
    fig, ax = figure("June departure intensity by weekday and hour", "Local hour", "Day of week")
    heat = test.groupby(["weekday", "hour"])["observed"].mean().unstack()
    tiles = ax.imshow(heat, aspect="auto", cmap="YlGnBu", extent=[-.5, 23.5, 6.5, -.5])
    fig.colorbar(tiles, ax=ax, label="Departures per station-hour")
    save(fig, "weekly-ridership-heatmap", SOURCE)
    fig, ax = figure("Hour-specific forecast error across June", "Local hour", "MAE (departures)")
    test.groupby("hour")[["poisson_error", "naive_error"]].mean().rename(
        columns={"poisson_error": "Poisson boosting", "naive_error": "Weekly naive"},
    ).plot(ax=ax)
    save(fig, "rush-hour-errors", SOURCE)
    fig, ax = figure("Station-level error on matched test hours", "MAE (departures)", "")
    test.groupby("station")[["poisson_error", "naive_error"]].mean().plot.barh(ax=ax)
    save(fig, "station-error-comparison", SOURCE)
    fig, ax = figure("A held-out summer week of hourly departures", "Local station time", "Departures")
    first = test[test.station.eq(grouped.rides.idxmax()) & test.time.lt("2024-06-08")]
    first.set_index("time")[["observed", "poisson", "lag168"]].plot(ax=ax)
    save(fig, "featured-station-week", SOURCE)
    fig, ax = figure("Member share of June departures at selected stations", "Recorded member fraction", "")
    grouped.member_share.sort_values().plot.barh(ax=ax, color="#16796b")
    save(fig, "membership-by-station", SOURCE)
    daily = test.groupby(["station", pd.Grouper(key="time", freq="D")])[["observed", "poisson", "lag168"]].sum()
    daily.to_csv(REPORT / "daily.csv", float_format="%.3f")
    report({"station_count": int(data.station_id.nunique()), "rides": int(data.observed.sum()),
            "training_station_hours": len(train), "test_station_hours": len(test), "test_june_departures": int(test.observed.sum()),
            "mae_departures": scores, "station_member_share": grouped.member_share.to_dict()})


if __name__ == "__main__":
    with threadpool_limits(limits=2):
        run()
