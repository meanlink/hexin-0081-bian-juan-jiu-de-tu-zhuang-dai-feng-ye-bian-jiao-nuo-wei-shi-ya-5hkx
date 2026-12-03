from decimal import Decimal


def seed(conn):
    conn.execute(
        """INSERT INTO map_bags (code,drawer,length_cm) VALUES ('BAG-M32','Upper Map Drawer',90)
           ON CONFLICT (code) DO NOTHING""",
    )
    conn.execute(
        """INSERT INTO edge_tracks (ref,bag_code,side) VALUES ('TRACK-L14','BAG-M32','left')
           ON CONFLICT (ref) DO NOTHING""",
    )
    with conn.cursor() as cursor:
        cursor.executemany(
            """INSERT INTO fold_marks (track_ref,mark_cm,shift_mm,crease_width_mm,dark_fraction)
               VALUES ('TRACK-L14',%s,%s,%s,%s) ON CONFLICT (track_ref,mark_cm) DO NOTHING""",
            [(i * 6, Decimal("5.6") if i == 7 else Decimal("0.10") + Decimal("0.03") * (i % 3),
              Decimal("4.2") if i == 7 else Decimal("1.10"), Decimal("0.85") if i == 7 else Decimal("0.19"))
             for i in range(1, 13)],
        )
