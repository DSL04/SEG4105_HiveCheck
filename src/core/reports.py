"""Generate compliance reports from the authorized hive summaries."""
import csv
from io import BytesIO, StringIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle

from src.core.strength import status

HEADERS = ("Hive", "Beekeeper", "First reading", "Last reading", "Latest frames",
           "Avg frames", "Readings", "Below 8", "Latest status")


def report_rows(hives):
    # Both export formats use the same values and contract threshold.
    return [(
        h["hive_id"], h["beekeeper"], h["first_at"].replace("T", " "),
        h["taken_at"].replace("T", " "), f'{h["frames"]:.1f}',
        f'{h["avg_frames"]:.1f}', h["reading_count"], h["low_count"], status(h["frames"]),
    ) for h in hives]


def csv_report(hives):
    output = StringIO(newline="")  # Build the download without a temporary file.
    writer = csv.writer(output)
    writer.writerow(HEADERS)
    writer.writerows(report_rows(hives))
    return output.getvalue()


def history_csv_report(readings):
    """Export authorized sensor observations in chronological order."""
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(("Hive", "Beekeeper", "Time", "Weight (kg)", "Temperature (C)",
                     "Sound (dB)", "Estimated frames", "Status"))
    writer.writerows((row["hive_id"], row["beekeeper"], row["taken_at"],
                      row["weight_kg"], row["temp_c"], row["sound_db"], row["frames"],
                      status(row["frames"])) for row in readings)
    return output.getvalue()


def pdf_report(hives):
    output = BytesIO()  # Keep the generated PDF in memory.
    doc = SimpleDocTemplate(output, pagesize=landscape(letter),
                            leftMargin=24, rightMargin=24, topMargin=30, bottomMargin=30)
    styles = getSampleStyleSheet()
    table = Table([HEADERS, *report_rows(hives)], repeatRows=1,
                  colWidths=[42, 85, 116, 116, 67, 63, 54, 50, 67])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#ffcb25")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F7F7F8")]),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
    ]))
    doc.build([
        Paragraph("HiveCheck — Compliance Report", styles["Title"]),
        Paragraph("Simulated observations only. The latest status uses the 8-frame contract threshold; "
                  "the below-8 count covers the available reading history.", styles["Normal"]),
        table,
    ])  # Paginate the table automatically for large hive sets.
    return output.getvalue()
