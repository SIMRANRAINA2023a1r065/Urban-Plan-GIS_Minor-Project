"""PostgreSQL / PostGIS persistence layer for Urban Planning Intelligence."""

import json
import math
import os
from pathlib import Path

from dotenv import load_dotenv
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


def get_database_url() -> str:
    return os.getenv("DATABASE_URL", "").strip()


def db_enabled() -> bool:
    return bool(get_database_url())


def _connect() -> psycopg.Connection:
    return psycopg.connect(get_database_url(), row_factory=dict_row)


def init_db() -> None:
    if not db_enabled():
        return
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("CREATE EXTENSION IF NOT EXISTS postgis;")
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS layer_features (
                id BIGSERIAL PRIMARY KEY,
                layer_name TEXT NOT NULL,
                feature_idx INTEGER NOT NULL,
                properties JSONB NOT NULL DEFAULT '{}'::jsonb,
                geom geometry(Geometry, 4326) NOT NULL
            );
            """
        )
        cur.execute("CREATE INDEX IF NOT EXISTS idx_layer_features_layer ON layer_features (layer_name);")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_layer_features_geom ON layer_features USING GIST (geom);")
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS app_meta (
                key TEXT PRIMARY KEY,
                value JSONB NOT NULL
            );
            """
        )
        conn.commit()


def check_db() -> dict:
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT PostGIS_Version() AS version;")
        row = cur.fetchone()
        return {"database": "postgis", "postgis_version": row["version"] if row else None}


def load_layer_db(name: str) -> dict:
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT properties, ST_AsGeoJSON(geom) AS geom_json
            FROM layer_features
            WHERE layer_name = %s
            ORDER BY feature_idx ASC;
            """,
            (name,),
        )
        features = [
            {
                "type": "Feature",
                "geometry": json.loads(row["geom_json"]),
                "properties": row["properties"] or {},
            }
            for row in cur.fetchall()
        ]
        return {"type": "FeatureCollection", "features": features}


def save_layer_db(name: str, fc: dict) -> None:
    features = fc.get("features") or []
    rows = [
        (
            name,
            idx,
            Jsonb(feat.get("properties") or {}),
            json.dumps(feat["geometry"]),
        )
        for idx, feat in enumerate(features, start=1)
        if feat.get("geometry") is not None
    ]
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM layer_features WHERE layer_name = %s;", (name,))
        if rows:
            cur.executemany(
                """
                INSERT INTO layer_features (layer_name, feature_idx, properties, geom)
                VALUES (%s, %s, %s, ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326));
                """,
                rows,
            )
        conn.commit()


def load_meta_db() -> dict:
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT key, value FROM app_meta;")
        return {row["key"]: row["value"] for row in cur.fetchall()}


def save_meta_db(meta: dict) -> None:
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM app_meta;")
        if meta:
            cur.executemany(
                "INSERT INTO app_meta (key, value) VALUES (%s, %s);",
                [(k, Jsonb(v)) for k, v in meta.items()],
            )
        conn.commit()


def spatial_summary_db(layer_names: list[str]) -> dict:
    with _connect() as conn, conn.cursor() as cur:

        # Count features in every layer
        cur.execute(
            """
            SELECT layer_name, COUNT(*) AS cnt
            FROM layer_features
            GROUP BY layer_name;
            """
        )
        counts = {
            row["layer_name"]: int(row["cnt"])
            for row in cur.fetchall()
        }

        # Building statistics: ignore empty or invalid geometries
        cur.execute(
            """
            SELECT
                COUNT(*) FILTER (
                    WHERE geom IS NOT NULL
                    AND NOT ST_IsEmpty(geom)
                    AND ST_IsValid(geom)
                ) AS cnt,

                COALESCE(
                    SUM(
                        CASE
                            WHEN geom IS NOT NULL
                            AND NOT ST_IsEmpty(geom)
                            AND ST_IsValid(geom)
                            THEN ST_Area(geom::geography)
                            ELSE 0
                        END
                    ), 0
                ) AS area_m2

            FROM layer_features
            WHERE layer_name = 'buildings';
            """
        )
        b_row = cur.fetchone() or {"cnt": 0, "area_m2": 0}

        # Road statistics: ignore empty or invalid geometries
        cur.execute(
            """
            SELECT
                COUNT(*) FILTER (
                    WHERE geom IS NOT NULL
                    AND NOT ST_IsEmpty(geom)
                    AND ST_IsValid(geom)
                ) AS cnt,

                COALESCE(
                    SUM(
                        CASE
                            WHEN geom IS NOT NULL
                            AND NOT ST_IsEmpty(geom)
                            AND ST_IsValid(geom)
                            THEN ST_Length(geom::geography)
                            ELSE 0
                        END
                    ), 0
                ) AS length_m

            FROM layer_features
            WHERE layer_name = 'roads';
            """
        )
        r_row = cur.fetchone() or {"cnt": 0, "length_m": 0}

    # Ensure all calculated values are finite
    area_m2 = float(b_row["area_m2"] or 0)
    length_m = float(r_row["length_m"] or 0)

    if not math.isfinite(area_m2):
        area_m2 = 0.0

    if not math.isfinite(length_m):
        length_m = 0.0

    built_up_m2 = round(area_m2, 1)
    road_km = round(length_m / 1000.0, 2)

    return {
        "buildings": {
            "count": int(b_row["cnt"] or 0),
            "total_area_m2": built_up_m2,
            "built_up_area_m2": built_up_m2,
        },
        "roads": {
            "count": int(r_row["cnt"] or 0),
            "segments": int(r_row["cnt"] or 0),
            "total_length_km": road_km,
            "length_km": road_km,
        },
        "layers": {
            name: counts.get(name, 0)
            for name in layer_names
        },
    }



def delete_all_db() -> None:
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("TRUNCATE TABLE layer_features, app_meta;")
        conn.commit()
