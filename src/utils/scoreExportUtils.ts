export interface ScoreExportRow {
  studentName?: string;
  studentEmail?: string;
  correctCount?: number;
  totalQuestions?: number;
  score?: number | null;
  submittedAt?: string | null;
}

export interface ScoreExportPayload {
  title: string;
  groupName?: string;
  totalSubmitted: number;
  avgScore: number | string;
  maxScore?: number | string;
  minScore?: number | string;
  rows: ScoreExportRow[];
}

function esc(val: unknown): string {
  return String(val ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function buildScoreReportHtml(payload: ScoreExportPayload): string {
  const nowStr = new Date().toLocaleString('vi-VN');
  const rowsHtml =
    payload.rows.length === 0
      ? `<tr><td colspan="5" style="text-align:center;padding:16px;color:#64748b;">Chưa có bài nộp nào.</td></tr>`
      : payload.rows
          .map(
            (r, idx) => `
      <tr>
        <td style="border:1px solid #cbd5e1;padding:8px;text-align:center;">${idx + 1}</td>
        <td style="border:1px solid #cbd5e1;padding:8px;font-weight:bold;">${esc(r.studentName || r.studentEmail || 'Thí sinh')}</td>
        <td style="border:1px solid #cbd5e1;padding:8px;">${esc(r.studentEmail || '—')}</td>
        <td style="border:1px solid #cbd5e1;padding:8px;text-align:center;">${esc(r.correctCount ?? 0)}/${esc(r.totalQuestions ?? 0)}</td>
        <td style="border:1px solid #cbd5e1;padding:8px;text-align:center;font-weight:bold;color:#008689;">${esc(r.score ?? 0)}</td>
      </tr>`
          )
          .join('');

  return `<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8" />
<title>Bảng điểm - ${esc(payload.title)}</title>
<style>
  @page { size: A4; margin: 16mm; }
  body { font-family: "Times New Roman", Arial, sans-serif; color: #0f172a; margin: 0; padding: 20px; }
  h1 { font-size: 18px; margin: 0 0 6px; text-transform: uppercase; text-align: center; }
  .meta { font-size: 12px; color: #475569; text-align: center; margin-bottom: 16px; }
  .stats { display: flex; gap: 12px; margin-bottom: 16px; font-size: 12px; }
  .stat-box { flex: 1; border: 1px solid #cbd5e1; border-radius: 6px; padding: 8px 10px; background: #f8fafc; }
  table { width: 100%; border-collapse: collapse; font-size: 12px; }
  th { background: #e2e8f0; border: 1px solid #94a3b8; padding: 8px; text-align: left; }
</style>
</head>
<body>
  <h1>BẢNG TỔNG HỢP ĐIỂM BÀI KIỂM TRA</h1>
  <div class="meta">
    <div><strong>Đề thi:</strong> ${esc(payload.title)}${payload.groupName ? ` · <strong>Lớp:</strong> ${esc(payload.groupName)}` : ''}</div>
    <div>Ngày xuất: ${esc(nowStr)}</div>
  </div>
  <div class="stats">
    <div class="stat-box"><strong>Tổng lượt nộp:</strong> ${esc(payload.totalSubmitted)}</div>
    <div class="stat-box"><strong>Điểm trung bình:</strong> ${esc(payload.avgScore)}</div>
    ${payload.maxScore !== undefined ? `<div class="stat-box"><strong>Cao nhất / Thấp nhất:</strong> ${esc(payload.maxScore)} / ${esc(payload.minScore ?? 0)}</div>` : ''}
  </div>
  <table>
    <thead>
      <tr>
        <th style="width:45px;text-align:center;">STT</th>
        <th>Họ và tên</th>
        <th>Email</th>
        <th style="width:90px;text-align:center;">Số câu đúng</th>
        <th style="width:80px;text-align:center;">Điểm (10)</th>
      </tr>
    </thead>
    <tbody>
      ${rowsHtml}
    </tbody>
  </table>
</body>
</html>`;
}

export function exportScoresToWord(payload: ScoreExportPayload): void {
  const html = buildScoreReportHtml(payload);
  const blob = new Blob(['\ufeff', html], { type: 'application/msword;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  const safeName = (payload.title || 'bang-diem').replace(/[^a-zA-Z0-9_\-\u00C0-\u1EF9 ]/g, '').trim() || 'bang-diem';
  a.href = url;
  a.download = `${safeName}-bang-diem.doc`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function exportScoresToPdf(payload: ScoreExportPayload): boolean {
  const html = buildScoreReportHtml(payload);
  const win = window.open('', '_blank', 'width=900,height=700');
  if (win) {
    win.document.open();
    win.document.write(html);
    win.document.close();
    win.focus();
    window.setTimeout(() => {
      win.print();
    }, 250);
    return true;
  }
  if (typeof document === 'undefined') return false;
  const iframe = document.createElement('iframe');
  iframe.setAttribute('aria-hidden', 'true');
  iframe.style.position = 'fixed';
  iframe.style.right = '0';
  iframe.style.bottom = '0';
  iframe.style.width = '0';
  iframe.style.height = '0';
  iframe.style.border = '0';
  document.body.appendChild(iframe);
  const frameDoc = iframe.contentDocument || iframe.contentWindow?.document;
  if (frameDoc) {
    frameDoc.open();
    frameDoc.write(html);
    frameDoc.close();
    window.setTimeout(() => {
      try {
        iframe.contentWindow?.focus();
        iframe.contentWindow?.print();
      } catch {}
      window.setTimeout(() => {
        iframe.remove();
      }, 1500);
    }, 250);
    return true;
  }
  iframe.remove();
  return false;
}
