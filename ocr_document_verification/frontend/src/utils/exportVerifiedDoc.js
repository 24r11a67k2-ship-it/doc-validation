import { Document, Packer, Paragraph, Table, TableCell, TableRow, TextRun, WidthType } from "docx";
import { jsPDF } from "jspdf";

function triggerDownload(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

function getDynamicVerifiedFields(comparison) {
  const rows = comparison?.rows || comparison?.comparison_result?.rows || [];
  return rows.map((row) => {
    const correctedValue =
      row.document_b_display && row.document_b_display !== "Missing"
        ? row.document_b_display
        : row.document_a_display && row.document_a_display !== "Missing"
        ? row.document_a_display
        : "Missing";

    return {
      fieldName: row.field_name || "",
      label: row.label || row.field_name || "Field",
      correctedValue: String(correctedValue),
      originalVerification: String(row.document_b_raw ?? "Missing"),
      referenceValue: String(row.document_a_display ?? "Missing"),
      autoCorrected: Boolean(row.auto_corrected),
      status: row.status || "",
    };
  });
}

export function downloadVerifiedTxt(comparison) {
  const fields = getDynamicVerifiedFields(comparison);
  const compId = String(comparison?.id || comparison?.comparison_id || "document").slice(0, 8);
  const schemaName = comparison?.schema?.name || comparison?.schema_name || "Verified Document";

  const lines = [
    `VERIFIED DOCUMENT (${schemaName})`,
    `Comparison ID: ${comparison?.id || comparison?.comparison_id || "N/A"}`,
    "=".repeat(50),
    "",
    ...fields.map((f) => `${f.label}: ${f.correctedValue}`),
    "",
    "=".repeat(50),
    "Auto-Correction Audit Log:",
  ];

  const corrections = fields.filter((f) => f.autoCorrected);
  if (corrections.length === 0) {
    lines.push("- No auto-corrections needed; all fields matched reference.");
  } else {
    corrections.forEach((f) => {
      lines.push(`- ${f.label}: '${f.originalVerification}' -> '${f.correctedValue}'`);
    });
  }

  triggerDownload(new Blob([lines.join("\n")], { type: "text/plain;charset=utf-8" }), `verified_${compId}.txt`);
}

export function downloadVerifiedCsv(comparison) {
  const fields = getDynamicVerifiedFields(comparison);
  const compId = String(comparison?.id || comparison?.comparison_id || "document").slice(0, 8);

  const escapeCsv = (val) => `"${String(val).replace(/"/g, '""')}"`;
  const headers = ["Field", "Verified Value", "Original Verification OCR", "Reference Value", "Auto Corrected", "Status"];
  const csvRows = [
    headers.map(escapeCsv).join(","),
    ...fields.map((f) =>
      [f.label, f.correctedValue, f.originalVerification, f.referenceValue, f.autoCorrected ? "Yes" : "No", f.status]
        .map(escapeCsv)
        .join(",")
    ),
  ];

  triggerDownload(new Blob([csvRows.join("\n")], { type: "text/csv;charset=utf-8" }), `verified_${compId}.csv`);
}

export async function downloadVerifiedDocx(comparison) {
  const fields = getDynamicVerifiedFields(comparison);
  const compId = String(comparison?.id || comparison?.comparison_id || "document").slice(0, 8);
  const schemaName = comparison?.schema?.name || comparison?.schema_name || "Verified Document";

  const tableRows = [
    new TableRow({
      children: ["Field", "Verified Value", "Verification Note"].map(
        (headerText) =>
          new TableCell({
            width: { size: 33, type: WidthType.PERCENTAGE },
            children: [new Paragraph({ children: [new TextRun({ text: headerText, bold: true })] })],
          })
      ),
    }),
    ...fields.map(
      (f) =>
        new TableRow({
          children: [
            new TableCell({ children: [new Paragraph(f.label)] }),
            new TableCell({ children: [new Paragraph(f.correctedValue)] }),
            new TableCell({
              children: [
                new Paragraph(
                  f.autoCorrected ? `Auto-corrected from '${f.originalVerification}'` : "Matched Reference"
                ),
              ],
            }),
          ],
        })
    ),
  ];

  const doc = new Document({
    sections: [
      {
        children: [
          new Paragraph({
            children: [new TextRun({ text: `Verified Document — ${schemaName}`, bold: true, size: 32 })],
          }),
          new Paragraph({
            text: `Comparison ID: ${comparison?.id || comparison?.comparison_id || "N/A"}`,
            spacing: { after: 240 },
          }),
          new Table({
            width: { size: 100, type: WidthType.PERCENTAGE },
            rows: tableRows,
          }),
        ],
      },
    ],
  });

  const blob = await Packer.toBlob(doc);
  triggerDownload(blob, `verified_${compId}.docx`);
}

export function downloadVerifiedPdf(comparison) {
  const fields = getDynamicVerifiedFields(comparison);
  const compId = String(comparison?.id || comparison?.comparison_id || "document").slice(0, 8);
  const schemaName = comparison?.schema?.name || comparison?.schema_name || "Verified Document";

  const pdf = new jsPDF();
  pdf.setFont("helvetica", "bold");
  pdf.setFontSize(16);
  pdf.text(`Verified Document — ${schemaName}`, 14, 20);

  pdf.setFont("helvetica", "normal");
  pdf.setFontSize(10);
  pdf.text(`Comparison ID: ${comparison?.id || comparison?.comparison_id || "N/A"}`, 14, 28);

  let y = 40;
  fields.forEach((f) => {
    if (y > 270) {
      pdf.addPage();
      y = 20;
    }
    pdf.setFont("helvetica", "bold");
    pdf.setFontSize(11);
    pdf.text(`${f.label}:`, 14, y);

    pdf.setFont("helvetica", "normal");
    pdf.text(f.correctedValue, 70, y);

    if (f.autoCorrected) {
      pdf.setFont("helvetica", "italic");
      pdf.setFontSize(9);
      pdf.text(`(Auto-corrected from '${f.originalVerification}')`, 70, y + 5);
      y += 14;
    } else {
      y += 10;
    }
  });

  pdf.save(`verified_${compId}.pdf`);
}