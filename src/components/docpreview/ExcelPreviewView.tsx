import React, { useState, useEffect, useMemo } from 'react';
import {
  X,
  Download,
  FileSpreadsheet,
  Search,
  Layers,
  AlertCircle,
  Loader2,
} from 'lucide-react';
import readXlsxFile from 'read-excel-file/browser';
import apiClient from '../../services/apiClient';
import {
  ParsedSpreadsheetWorkbook,
  parseCsvRows,
  getColumnLetter,
} from './spreadsheetUtils';

export interface ExcelPreviewViewProps {
  isOpen: boolean;
  safeFileUrl: string;
  resolvedFileUrl: string;
  fileName: string;
  fileSize?: string;
  ext: string;
  allowDownload: boolean;
  handleSafeClose: () => void;
  onDownload: () => void;
}

export const ExcelPreviewView: React.FC<ExcelPreviewViewProps> = ({
  isOpen,
  safeFileUrl,
  resolvedFileUrl,
  fileName,
  fileSize,
  ext,
  allowDownload,
  handleSafeClose,
  onDownload,
}) => {
  const [workbook, setWorkbook] = useState<ParsedSpreadsheetWorkbook | null>(null);
  const [activeSheetName, setActiveSheetName] = useState<string>('');
  const [isLoadingExcel, setIsLoadingExcel] = useState(false);
  const [excelError, setExcelError] = useState<string | null>(null);
  const [excelSearch, setExcelSearch] = useState('');
  const [visibleRowsLimit, setVisibleRowsLimit] = useState(100);

  // ── Load Excel natively with read-excel-file / CSV parser ──────────────
  useEffect(() => {
    if (!isOpen || !safeFileUrl) {
      setWorkbook(null);
      setActiveSheetName('');
      setExcelError(null);
      return;
    }

    let isMounted = true;
    setIsLoadingExcel(true);
    setExcelError(null);
    setVisibleRowsLimit(100);
    setExcelSearch('');

    apiClient
      .fetch(resolvedFileUrl)
      .then((res) => {
        if (!res.ok) {
          throw new Error(`HTTP ${res.status}: Không thể tải tệp bảng tính.`);
        }
        return res.arrayBuffer();
      })
      .then(async (ab) => {
        if (!isMounted) return;
        try {
          if (ext === 'csv') {
            const text = new TextDecoder('utf-8').decode(ab);
            const rows = parseCsvRows(text);
            setWorkbook({ SheetNames: ['CSV'], Sheets: { CSV: rows } });
            setActiveSheetName('CSV');
            setIsLoadingExcel(false);
            return;
          }
          if (ext === 'xls') {
            throw new Error('Định dạng .xls cũ chưa hỗ trợ xem trực tiếp vì lý do bảo mật — vui lòng bấm Tải về.');
          }
          const sheets = await readXlsxFile(ab);
          if (!isMounted) return;
          const sheetNames = sheets.map((s) => s.sheet || 'Sheet1');
          const sheetsMap: Record<string, any[][]> = {};
          sheets.forEach((s, idx) => {
            const name = s.sheet || `Sheet${idx + 1}`;
            sheetsMap[name] = s.data.map((r) =>
              r.map((cell) => (cell instanceof Date ? cell.toLocaleDateString('vi-VN') : cell ?? ''))
            );
          });
          setWorkbook({ SheetNames: sheetNames, Sheets: sheetsMap });
          if (sheetNames.length > 0) {
            setActiveSheetName(sheetNames[0]);
          }
          setIsLoadingExcel(false);
        } catch (parseErr: any) {
          throw new Error(parseErr?.message || 'Định dạng tệp Excel không hợp lệ hoặc bị mã hóa.');
        }
      })
      .catch((err: any) => {
        if (!isMounted) return;
        console.error('Lỗi khi đọc file Excel:', err);
        setExcelError(err.message || 'Không thể đọc nội dung tệp Excel.');
        setIsLoadingExcel(false);
      });

    return () => {
      isMounted = false;
    };
  }, [isOpen, safeFileUrl, resolvedFileUrl, ext]);

  const rawSheetRows = useMemo(() => {
    if (!workbook || !activeSheetName) return [];
    const sheet = workbook.Sheets[activeSheetName];
    return Array.isArray(sheet) ? (sheet as any[][]) : [];
  }, [workbook, activeSheetName]);

  const maxColumnsCount = useMemo(() => {
    let max = 0;
    const sampleLimit = Math.min(rawSheetRows.length, 300);
    for (let i = 0; i < sampleLimit; i++) {
      if (rawSheetRows[i]?.length > max) {
        max = rawSheetRows[i].length;
      }
    }
    return Math.max(max, 1);
  }, [rawSheetRows]);

  const filteredRows = useMemo(() => {
    if (!excelSearch.trim()) return rawSheetRows;
    const q = excelSearch.toLowerCase().trim();
    return rawSheetRows.filter((row, idx) => {
      if (idx === 0) return true;
      return row.some((cell) => String(cell ?? '').toLowerCase().includes(q));
    });
  }, [rawSheetRows, excelSearch]);

  const displayedRows = useMemo(
    () => filteredRows.slice(0, visibleRowsLimit),
    [filteredRows, visibleRowsLimit]
  );

  return (
    <div
      data-testid="docpreview-excel-modal"
      role="dialog"
      aria-modal="true"
      className="fixed inset-0 z-[65] flex items-center justify-center p-2 sm:p-4 md:p-6 bg-black/60 backdrop-blur-sm animate-fade-in select-none"
      onClick={handleSafeClose}
    >
      <div
        className="relative max-w-6xl w-full h-[92vh] bg-white rounded-2xl shadow-2xl border border-slate-200 overflow-hidden flex flex-col animate-scale-up"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Top Bar Header */}
        <div className="h-14 px-4 border-b border-slate-200 flex items-center justify-between bg-slate-50 shrink-0 gap-3">
          {/* File info */}
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-8 h-8 rounded-lg bg-emerald-50 text-emerald-700 border border-emerald-200 flex items-center justify-center shrink-0 shadow-sm">
              <FileSpreadsheet className="w-4 h-4" />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <span className="font-bold text-xs sm:text-sm text-slate-900 truncate max-w-[200px] sm:max-w-md">
                  {fileName}
                </span>
                {fileSize && (
                  <span className="text-[10px] text-emerald-700 bg-emerald-100/70 border border-emerald-200/60 font-mono px-1.5 py-0.5 rounded font-semibold shrink-0">
                    {fileSize}
                  </span>
                )}
              </div>
              {!isLoadingExcel && !excelError && rawSheetRows.length > 0 && (
                <p className="text-[10px] text-slate-500 font-medium">
                  {rawSheetRows.length.toLocaleString()} hàng • {maxColumnsCount} cột
                  {excelSearch && ` • Khớp ${filteredRows.length.toLocaleString()} hàng`}
                </p>
              )}
            </div>
          </div>

          {/* Quick Search in Sheet */}
          {!isLoadingExcel && !excelError && rawSheetRows.length > 0 && (
            <div className="hidden sm:flex items-center relative max-w-xs w-full">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 pointer-events-none" />
              <input
                data-testid="docpreview-excel-search-input"
                type="text"
                value={excelSearch}
                onChange={(e) => setExcelSearch(e.target.value)}
                placeholder="Tìm kiếm trong bảng..."
                className="w-full text-xs pl-8 pr-7 py-1.5 bg-white border border-slate-200 rounded-lg focus:outline-hidden focus:ring-1 focus:ring-emerald-500 focus:border-emerald-500 text-slate-800 placeholder-slate-400"
              />
              {excelSearch && (
                <button
                  data-testid="docpreview-excel-search-clear-btn"
                  type="button"
                  onClick={() => setExcelSearch('')}
                  className="absolute right-2 text-slate-400 hover:text-slate-600 p-0.5 rounded cursor-pointer"
                >
                  <X className="w-3 h-3" />
                </button>
              )}
            </div>
          )}

          {/* Actions */}
          <div className="flex items-center gap-2 shrink-0">
            {allowDownload && (
              <button
                data-testid="docpreview-excel-download-btn"
                type="button"
                onClick={onDownload}
                className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 active:scale-95 text-white text-xs font-semibold flex items-center gap-1.5 shadow-sm transition-all cursor-pointer"
                title="Tải tệp Excel về máy"
              >
                <Download className="w-3.5 h-3.5" />
                <span>Tải về</span>
              </button>
            )}
            <button
              data-testid="docpreview-excel-close-btn"
              type="button"
              onClick={handleSafeClose}
              className="p-1.5 rounded-lg hover:bg-slate-200 text-slate-400 hover:text-slate-700 transition-colors cursor-pointer"
              title="Đóng xem trước"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Sheet Selector Tabs Bar */}
        {workbook && workbook.SheetNames && workbook.SheetNames.length > 0 && (
          <div className="h-9 px-4 border-b border-slate-200 bg-slate-100 flex items-center gap-1 overflow-x-auto shrink-0 scrollbar-none">
            <span className="text-[10px] text-slate-400 font-semibold uppercase tracking-wider mr-1 flex items-center gap-1 shrink-0">
              <Layers className="w-3 h-3" /> Trang tính:
            </span>
            {workbook.SheetNames.map((sheetName: string, idx: number) => (
              <button
                data-testid={`docpreview-excel-sheet-tab-${idx}`}
                key={sheetName}
                type="button"
                onClick={() => {
                  setActiveSheetName(sheetName);
                  setVisibleRowsLimit(100);
                }}
                className={`px-3 py-1 text-xs font-semibold rounded-t-md transition-all shrink-0 cursor-pointer border-t-2 ${
                  activeSheetName === sheetName
                    ? 'bg-white text-emerald-700 border-emerald-600 shadow-sm'
                    : 'text-slate-600 hover:text-slate-900 hover:bg-slate-200 border-transparent'
                }`}
              >
                {sheetName}
              </button>
            ))}
          </div>
        )}

        {/* Main Grid Body */}
        <div className="flex-1 w-full bg-slate-100 overflow-auto relative">
          {isLoadingExcel ? (
            <div className="absolute inset-0 flex flex-col items-center justify-center p-6 text-center bg-white/80 backdrop-blur-sm">
              <Loader2 className="w-8 h-8 text-emerald-600 animate-spin mb-3" />
              <h4 className="font-bold text-sm text-slate-800">
                Đang phân tích bảng tính Excel...
              </h4>
              <p className="text-xs text-slate-500 mt-1 max-w-sm">
                Hệ thống đang đọc cấu trúc dữ liệu bảng tính trực tiếp trong trình duyệt để hiển thị nguyên vẹn.
              </p>
            </div>
          ) : excelError ? (
            <div className="absolute inset-0 flex flex-col items-center justify-center p-6 text-center bg-white">
              <div className="w-12 h-12 rounded-2xl bg-amber-50 text-amber-600 border border-amber-200 flex items-center justify-center mb-3">
                <AlertCircle className="w-6 h-6" />
              </div>
              <h4 className="font-bold text-sm text-slate-800">
                Không thể mở xem trực tuyến tệp bảng tính này
              </h4>
              <p className="text-xs text-slate-500 mt-1 max-w-md">{excelError}</p>
              <div className="mt-4 flex items-center gap-2">
                {allowDownload && (
                  <button
                    data-testid="docpreview-excel-error-download-btn"
                    type="button"
                    onClick={onDownload}
                    className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white font-semibold text-xs flex items-center gap-1.5 shadow-sm transition-all cursor-pointer"
                  >
                    <Download className="w-4 h-4" />
                    <span>Tải tệp về mở trên Excel</span>
                  </button>
                )}
              </div>
            </div>
          ) : rawSheetRows.length === 0 ? (
            <div className="absolute inset-0 flex flex-col items-center justify-center p-6 text-center bg-white">
              <FileSpreadsheet className="w-10 h-10 text-slate-300 mb-2" />
              <p className="text-xs text-slate-500 font-medium">
                Trang tính "{activeSheetName}" không có dữ liệu để hiển thị.
              </p>
            </div>
          ) : (
            <div className="min-w-full inline-block align-top bg-white">
              <table className="w-full border-collapse text-left text-xs">
                <thead className="sticky top-0 z-20 bg-slate-100 text-slate-600 shadow-sm select-none">
                  <tr>
                    <th className="sticky left-0 z-30 bg-slate-200 text-slate-500 border-b border-r border-slate-300 w-12 px-2 py-1.5 text-center font-mono text-[10px] uppercase font-bold">
                      #
                    </th>
                    {Array.from({ length: maxColumnsCount }).map((_, cIdx) => (
                      <th
                        key={cIdx}
                        className="border-b border-r border-slate-200 px-3 py-1.5 font-mono text-[11px] font-semibold text-slate-600 text-center uppercase min-w-[120px]"
                      >
                        {getColumnLetter(cIdx)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {displayedRows.map((row, rIdx) => {
                    const isHeaderRow = rIdx === 0;
                    return (
                      <tr
                        key={rIdx}
                        className={`transition-colors ${
                          isHeaderRow
                            ? 'bg-slate-50/90 font-semibold text-slate-900 border-b-2 border-slate-200'
                            : rIdx % 2 === 0
                            ? 'bg-white hover:bg-emerald-50/40'
                            : 'bg-slate-50/30 hover:bg-emerald-50/40'
                        }`}
                      >
                        <td className="sticky left-0 z-10 bg-slate-100 text-slate-400 border-r border-slate-200 px-2 py-1.5 text-center font-mono text-[10px] select-none font-medium">
                          {rIdx + 1}
                        </td>
                        {Array.from({ length: maxColumnsCount }).map((_, cIdx) => {
                          const cellVal = row[cIdx];
                          const cellStr = cellVal !== undefined && cellVal !== null ? String(cellVal) : '';
                          const isNumeric = cellStr !== '' && !isNaN(Number(cellStr));
                          return (
                            <td
                              key={cIdx}
                              className={`border-r border-slate-100 px-3 py-1.5 text-[11px] text-slate-700 whitespace-nowrap max-w-xs truncate ${
                                isNumeric ? 'text-right font-mono' : 'text-left'
                              }`}
                              title={cellStr}
                            >
                              {cellStr}
                            </td>
                          );
                        })}
                      </tr>
                    );
                  })}
                </tbody>
              </table>

              {displayedRows.length < filteredRows.length && (
                <div className="p-4 bg-slate-50 border-t border-slate-200 flex flex-col sm:flex-row items-center justify-between gap-3 text-xs text-slate-600">
                  <span>
                    Đang hiển thị <strong>{displayedRows.length.toLocaleString()}</strong> trong tổng số{' '}
                    <strong>{filteredRows.length.toLocaleString()}</strong> hàng
                  </span>
                  <div className="flex items-center gap-2">
                    <button
                      data-testid="docpreview-excel-load-more-btn"
                      type="button"
                      onClick={() => setVisibleRowsLimit((prev) => prev + 100)}
                      className="px-3 py-1.5 rounded-lg bg-white border border-slate-200 hover:bg-slate-100 text-slate-700 font-medium transition-colors cursor-pointer shadow-sm"
                    >
                      + Xem thêm 100 hàng
                    </button>
                    <button
                      data-testid="docpreview-excel-load-all-btn"
                      type="button"
                      onClick={() => setVisibleRowsLimit(filteredRows.length)}
                      className="px-3 py-1.5 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-700 hover:bg-emerald-100 font-semibold transition-colors cursor-pointer"
                    >
                      Xem toàn bộ ({filteredRows.length.toLocaleString()} hàng)
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
