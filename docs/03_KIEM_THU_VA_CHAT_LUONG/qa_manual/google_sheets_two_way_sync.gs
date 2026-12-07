/**
 * QUIZGEN AI — ĐỒNG BỘ 2 CHIỀU TỰ ĐỘNG (5 TAB TESTER <-> 3 TAB DEV)
 * Hỗ trợ: Tách riêng Ghi chú (Cột I) & Ảnh chụp lỗi (Cột J), đồng bộ CellImage bằng setValue(getValue()),
 * tự nới chiều cao dòng 180px, phóng to Popup Lightbox & cảnh báo nếu dán nhầm ảnh nổi (OverGridImage).
 *
 * Hướng dẫn cập nhật (15 giây):
 *   1. Mở Google Sheet -> Tiện ích mở rộng -> Apps Script
 *   2. Ctrl+A xóa hết code cũ -> Dán toàn bộ code mới này -> Ctrl+S Lưu -> F5 Google Sheet
 */

function onOpen() {
  SpreadsheetApp.getUi()
    .createMenu("🔄 Đồng bộ QA")
    .addItem("Quét & đồng bộ lại toàn bộ lỗi (kèm ảnh)", "dongBoToanBoLoi")
    .addSeparator()
    .addItem("🖼️ Xem ảnh ô đang chọn phóng to (Popup)", "xemAnhPhongTo")
    .addItem("🔍 Mở rộng mọi dòng có ảnh (180px)", "moRongTatCaDongCoAnh")
    .addItem("🔍 Phóng to dòng đang chọn (280px)", "phongToDongDangChon")
    .addItem("↩️ Thu gọn dòng đang chọn (32px)", "thuGonDongDangChon")
    .addToUi();
}

function getTabConfig_(sheetName) {
  if (!sheetName) return null;
  if (sheetName.indexOf("1_") === 0) return { kind: "tester", targetPrefix: "6_Dev", startRow: 2, isQuanta: false, imgCol: 10, fixCol: 11, maxCol: 13, editEndCol: 10 };
  if (sheetName.indexOf("2_") === 0) return { kind: "tester", targetPrefix: "6_Dev", startRow: 2, isQuanta: false, imgCol: 10, fixCol: 11, maxCol: 13, editEndCol: 10 };
  if (sheetName.indexOf("3_") === 0) return { kind: "tester", targetPrefix: "7_Dev", startRow: 2, isQuanta: false, imgCol: 10, fixCol: 11, maxCol: 13, editEndCol: 10 };
  if (sheetName.indexOf("4_") === 0) return { kind: "tester", targetPrefix: "7_Dev", startRow: 2, isQuanta: false, imgCol: 10, fixCol: 11, maxCol: 13, editEndCol: 10 };
  if (sheetName.indexOf("5_") === 0) return { kind: "tester", targetPrefix: "8_Dev", startRow: 6, isQuanta: true,  imgCol: 11, fixCol: 12, maxCol: 14, editEndCol: 11 };
  if (sheetName.indexOf("6_Dev") === 0) return { kind: "dev", isQuantaDev: false, startRow: 6, imgCol: 10, fixCol: 11, timeCol: 14 };
  if (sheetName.indexOf("7_Dev") === 0) return { kind: "dev", isQuantaDev: false, startRow: 6, imgCol: 10, fixCol: 11, timeCol: 14 };
  if (sheetName.indexOf("8_Dev") === 0) return { kind: "dev", isQuantaDev: true,  startRow: 6, imgCol: 10, fixCol: 11, timeCol: 14 };
  return null;
}

function findSheetByPrefix_(ss, prefix) {
  var sheets = ss.getSheets();
  for (var i = 0; i < sheets.length; i++) {
    if (sheets[i].getName().indexOf(prefix) === 0) return sheets[i];
  }
  return null;
}

function findSourceSheet_(ss, recordedTabName, bugId) {
  if (recordedTabName) {
    var exact = ss.getSheetByName(recordedTabName);
    if (exact) return exact;
  }
  var idStr = String(bugId || "");
  if (idStr.indexOf("T1-") === 0) return findSheetByPrefix_(ss, "1_");
  if (idStr.indexOf("T2-") === 0) return findSheetByPrefix_(ss, "2_");
  if (idStr.indexOf("T3-") === 0) return findSheetByPrefix_(ss, "3_");
  if (idStr.indexOf("T4-") === 0) return findSheetByPrefix_(ss, "4_");
  if (idStr.indexOf("Q") === 0) return findSheetByPrefix_(ss, "5_");
  return null;
}

function needsDevAction_(testStatus, scoreVal, isQuanta) {
  var s = String(testStatus || "").trim();
  if (!s || s === "Chưa test") return false;
  if (!isQuanta) {
    return s === "FAIL - Lỗi";
  }
  if (
    s.indexOf("Đạt một phần") === 0 ||
    s.indexOf("Sai") === 0 ||
    s.indexOf("Lỗi") === 0 ||
    s.indexOf("Chưa an toàn") === 0
  ) {
    return true;
  }
  if (typeof scoreVal === "number" && !isNaN(scoreVal) && scoreVal < 1) {
    return true;
  }
  return false;
}

function isPassStatus_(testStatus, scoreVal, isQuanta) {
  var s = String(testStatus || "").trim();
  if (!isQuanta) return s === "PASS - Đạt";
  if (typeof scoreVal === "number" && !isNaN(scoreVal)) return scoreVal >= 1;
  return s.indexOf("Đạt hoàn toàn") === 0;
}

function findRowById_(sheet, startRow, targetId) {
  var last = sheet.getLastRow();
  if (last < startRow) return -1;
  var vals = sheet.getRange(startRow, 1, last - startRow + 1, 1).getValues();
  for (var i = 0; i < vals.length; i++) {
    if (String(vals[i][0]).trim() === targetId) return startRow + i;
  }
  return -1;
}

function getNextDevRow_(devSheet) {
  var maxCheck = Math.max(6, Math.min(devSheet.getMaxRows(), 500));
  var vals = devSheet.getRange(6, 1, maxCheck - 5, 1).getValues();
  var lastUsed = 5;
  for (var i = 0; i < vals.length; i++) {
    if (String(vals[i][0]).trim() !== "") lastUsed = 6 + i;
  }
  return lastUsed + 1;
}

function formatNow_(ss) {
  return Utilities.formatDate(new Date(), ss.getSpreadsheetTimeZone(), "dd/MM HH:mm");
}

function isCellImageValue_(val, formula) {
  if (formula && String(formula).trim().toUpperCase().indexOf("=IMAGE") === 0) return true;
  return val !== null && typeof val === "object" && !(val instanceof Date);
}

function safeStr_(v) {
  if (v === null || v === undefined) return "";
  if (typeof v === "object") return "";
  return String(v);
}

function syncImageCellAndHeight_(srcSheet, srcRow, srcCol, dstSheet, dstRow, dstCol) {
  var srcCell = srcSheet.getRange(srcRow, srcCol);
  var dstCell = dstSheet.getRange(dstRow, dstCol);
  var formula = String(srcCell.getFormula() || "").trim();

  if (formula.toUpperCase().indexOf("=IMAGE") === 0) {
    dstCell.setFormula(formula);
    if (srcSheet.getRowHeight(srcRow) < 120) srcSheet.setRowHeight(srcRow, 140);
    if (dstSheet.getRowHeight(dstRow) < 160) dstSheet.setRowHeight(dstRow, 180);
    return;
  }

  var val = srcCell.getValue();
  var isImg = isCellImageValue_(val, formula);

  if (!isImg) {
    // Nếu cột Ảnh (J) trống nhưng Tester lỡ dán CellImage vào cột Ghi chú (I) -> lấy luôn ảnh từ cột I!
    var prevCell = srcSheet.getRange(srcRow, srcCol - 1);
    var prevFormula = String(prevCell.getFormula() || "").trim();
    var prevVal = prevCell.getValue();
    if (isCellImageValue_(prevVal, prevFormula)) {
      if (prevFormula.toUpperCase().indexOf("=IMAGE") === 0) {
        dstCell.setFormula(prevFormula);
      } else {
        dstCell.setValue(prevVal);
      }
      if (srcSheet.getRowHeight(srcRow) < 120) srcSheet.setRowHeight(srcRow, 140);
      if (dstSheet.getRowHeight(dstRow) < 160) dstSheet.setRowHeight(dstRow, 180);
      return;
    }
  }

  // Dùng setValue(getValue()) — chuẩn chính thức của Google Apps Script để chép CellImage xuyên tab!
  try {
    dstCell.setValue(val);
  } catch (err) {
    srcCell.copyTo(dstCell, SpreadsheetApp.CopyPasteType.PASTE_NORMAL, false);
  }

  if (isImg) {
    if (srcSheet.getRowHeight(srcRow) < 120) srcSheet.setRowHeight(srcRow, 140);
    if (dstSheet.getRowHeight(dstRow) < 160) dstSheet.setRowHeight(dstRow, 180);
  }
}

function syncTesterRowToDev_(ss, srcSheet, cfg, rowIdx) {
  var row = srcSheet.getRange(rowIdx, 1, 1, cfg.maxCol).getValues()[0];
  var id = safeStr_(row[0]).trim();
  if (!id || id.indexOf("▶") === 0) return;

  var testStatus = safeStr_(row[5]).trim();
  var scoreVal = cfg.isQuanta ? row[6] : "";
  var devSheet = findSheetByPrefix_(ss, cfg.targetPrefix);
  if (!devSheet) return;
  var devCfg = getTabConfig_(devSheet.getName());
  var devImgCol = devCfg ? devCfg.imgCol : 10;
  var devFixCol = devCfg ? devCfg.fixCol : 11;

  var devRow = findRowById_(devSheet, 6, id);
  var nowStr = formatNow_(ss);
  var currentFix = safeStr_(row[cfg.fixCol - 1]).trim() || "Chờ Dev nhận";
  var devNote = safeStr_(row[cfg.fixCol]);
  var techId = safeStr_(row[cfg.fixCol + 1]);

  if (needsDevAction_(testStatus, scoreVal, cfg.isQuanta)) {
    if (cfg.isQuanta) {
      var expected1pt = "Chuẩn bị: " + safeStr_(row[2]) + "\n→ Đúng 1đ: " + safeStr_(row[4]);
      if (devRow === -1) {
        devRow = getNextDevRow_(devSheet);
        if (devRow > devSheet.getMaxRows()) devSheet.insertRowsAfter(devSheet.getMaxRows(), 20);
        devSheet.getRange(devRow, 1, 1, 14).setValues([[
          id, safeStr_(row[1]), safeStr_(row[3]), expected1pt,
          testStatus, scoreVal, safeStr_(row[7]), safeStr_(row[8]), safeStr_(row[9]), "",
          currentFix, devNote, techId, nowStr
        ]]);
        if (!safeStr_(row[cfg.fixCol - 1]).trim()) {
          srcSheet.getRange(rowIdx, cfg.fixCol).setValue("Chờ Dev nhận");
        }
      } else {
        devSheet.getRange(devRow, 5, 1, 5).setValues([[testStatus, scoreVal, safeStr_(row[7]), safeStr_(row[8]), safeStr_(row[9])]]);
        if (techId) devSheet.getRange(devRow, 13).setValue(techId);
        devSheet.getRange(devRow, 14).setValue(nowStr);
      }
      syncImageCellAndHeight_(srcSheet, rowIdx, cfg.imgCol, devSheet, devRow, devImgCol);
    } else {
      var actionExp = safeStr_(row[3]) + "\n→ Đúng phải là: " + safeStr_(row[4]);
      if (devRow === -1) {
        devRow = getNextDevRow_(devSheet);
        if (devRow > devSheet.getMaxRows()) devSheet.insertRowsAfter(devSheet.getMaxRows(), 20);
        devSheet.getRange(devRow, 1, 1, 14).setValues([[
          id, srcSheet.getName(), safeStr_(row[1]), safeStr_(row[2]), actionExp,
          testStatus, safeStr_(row[6]), safeStr_(row[7]), safeStr_(row[8]), "",
          currentFix, devNote, techId, nowStr
        ]]);
        if (!safeStr_(row[cfg.fixCol - 1]).trim()) {
          srcSheet.getRange(rowIdx, cfg.fixCol).setValue("Chờ Dev nhận");
        }
      } else {
        devSheet.getRange(devRow, 6, 1, 4).setValues([[testStatus, safeStr_(row[6]), safeStr_(row[7]), safeStr_(row[8])]]);
        if (techId) devSheet.getRange(devRow, 13).setValue(techId);
        devSheet.getRange(devRow, 14).setValue(nowStr);
      }
      syncImageCellAndHeight_(srcSheet, rowIdx, cfg.imgCol, devSheet, devRow, devImgCol);
    }
  } else if (!testStatus || testStatus === "Chưa test") {
    srcSheet.getRange(rowIdx, cfg.fixCol, 1, 2).clearContent();
    if (devRow !== -1) {
      devSheet.deleteRow(devRow);
    }
  } else if (devRow !== -1) {
    if (cfg.isQuanta) {
      devSheet.getRange(devRow, 5, 1, 5).setValues([[testStatus, scoreVal, safeStr_(row[7]), safeStr_(row[8]), safeStr_(row[9])]]);
    } else {
      devSheet.getRange(devRow, 6, 1, 4).setValues([[testStatus, safeStr_(row[6]), safeStr_(row[7]), safeStr_(row[8])]]);
    }
    syncImageCellAndHeight_(srcSheet, rowIdx, cfg.imgCol, devSheet, devRow, devImgCol);
    devSheet.getRange(devRow, 14).setValue(nowStr);
    if (isPassStatus_(testStatus, scoreVal, cfg.isQuanta)) {
      devSheet.getRange(devRow, devFixCol).setValue("Đã test lại - OK");
      srcSheet.getRange(rowIdx, cfg.fixCol).setValue("Đã test lại - OK");
    }
  }
}

function syncDevRowToTester_(ss, devSheet, devCfg, rowIdx) {
  var row = devSheet.getRange(rowIdx, 1, 1, 14).getValues()[0];
  var id = safeStr_(row[0]).trim();
  if (!id) return;

  var recordedTab = devCfg.isQuantaDev ? "" : safeStr_(row[1]).trim();
  var srcSheet = findSourceSheet_(ss, recordedTab, id);
  if (!srcSheet) return;
  var srcCfg = getTabConfig_(srcSheet.getName());
  if (!srcCfg || srcCfg.kind !== "tester") return;

  var srcRow = findRowById_(srcSheet, srcCfg.startRow, id);
  if (srcRow === -1) return;

  srcSheet.getRange(srcRow, srcCfg.fixCol, 1, 2).setValues([[safeStr_(row[10]), safeStr_(row[11])]]);
  devSheet.getRange(rowIdx, 14).setValue(formatNow_(ss));
}

function onEdit(e) {
  if (!e || !e.range) return;
  var sheet = e.range.getSheet();
  var cfg = getTabConfig_(sheet.getName());
  if (!cfg) return;

  var startRow = e.range.getRow();
  var endRow = e.range.getLastRow();
  var startCol = e.range.getColumn();
  var endCol = e.range.getLastColumn();
  if (endRow < cfg.startRow) return;

  var lock = null;
  try {
    lock = LockService.getDocumentLock();
    lock.tryLock(4000);
  } catch (err) {}

  try {
    var ss = e.source || SpreadsheetApp.getActiveSpreadsheet();
    var rFrom = Math.max(startRow, cfg.startRow);

    if (cfg.kind === "tester" && startCol <= cfg.editEndCol && endCol >= 6) {
      for (var r = rFrom; r <= endRow; r++) {
        syncTesterRowToDev_(ss, sheet, cfg, r);
      }
    } else if (cfg.kind === "dev" && startCol <= 12 && endCol >= 11) {
      for (var r2 = rFrom; r2 <= endRow; r2++) {
        syncDevRowToTester_(ss, sheet, cfg, r2);
      }
    }
  } finally {
    try {
      if (lock) lock.releaseLock();
    } catch (err2) {}
  }
}

function dongBoToanBoLoi() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var sheets = ss.getSheets();
  var count = 0;
  var floatingWarnings = [];

  for (var i = 0; i < sheets.length; i++) {
    var sh = sheets[i];
    var cfg = getTabConfig_(sh.getName());
    if (!cfg || cfg.kind !== "tester") continue;

    // Kiểm tra xem có ảnh dán nổi (OverGridImage) vô tình đè lên bảng không
    try {
      var imgs = sh.getImages();
      if (imgs && imgs.length > 0) {
        floatingWarnings.push(sh.getName() + " (" + imgs.length + " ảnh nổi)");
      }
    } catch (eImg) {}

    var last = sh.getLastRow();
    if (last < cfg.startRow) continue;
    var vals = sh.getRange(cfg.startRow, 1, last - cfg.startRow + 1, cfg.fixCol).getValues();
    for (var r = 0; r < vals.length; r++) {
      var id = safeStr_(vals[r][0]).trim();
      if (!id || id.indexOf("▶") === 0) continue;
      var sc = cfg.isQuanta ? vals[r][6] : "";
      var st = safeStr_(vals[r][5]).trim();
      var hasStaleFix = safeStr_(vals[r][cfg.fixCol - 1]).trim() !== "";
      if (needsDevAction_(st, sc, cfg.isQuanta) || ((!st || st === "Chưa test") && hasStaleFix)) {
        syncTesterRowToDev_(ss, sh, cfg, cfg.startRow + r);
        if (needsDevAction_(st, sc, cfg.isQuanta)) count++;
      }
    }
  }

  for (var j = 0; j < sheets.length; j++) {
    var devSh = sheets[j];
    var devCfg = getTabConfig_(devSh.getName());
    if (!devCfg || devCfg.kind !== "dev") continue;
    var devLast = devSh.getLastRow();
    if (devLast < 6) continue;
    var devVals = devSh.getRange(6, 1, devLast - 5, 1).getValues();
    for (var dr = 0; dr < devVals.length; dr++) {
      if (safeStr_(devVals[dr][0]).trim()) {
        syncDevRowToTester_(ss, devSh, devCfg, 6 + dr);
      }
    }
  }

  var msg = "Đã quét & đồng bộ xong " + count + " mục cần xử lý (kèm ảnh) giữa Tab 1..5 và 3 Tab Dev!";
  if (floatingWarnings.length > 0) {
    msg += "\n\n⚠️ LƯU Ý: Phát hiện ảnh đang dán kiểu NỔI (nằm đè lên ô) tại: " + floatingWarnings.join(", ") +
      ".\nHãy bấm chuột phải vào ảnh đó -> chọn 'Đặt hình ảnh vào ô đã chọn' ở đúng Cột J rồi bấm Đồng bộ lại!";
  }
  SpreadsheetApp.getUi().alert(msg);
}

function xemAnhPhongTo() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var sh = ss.getActiveSheet();
  var cell = sh.getActiveCell();
  if (!cell) return;

  var formula = String(cell.getFormula() || "").trim();
  var val = cell.getValue();
  var imgUrl = "";

  if (formula.toUpperCase().indexOf("=IMAGE") === 0) {
    var m = formula.match(/"([^"]+)"/);
    if (m) imgUrl = m[1];
  } else if (typeof val === "string") {
    var txt = val.trim();
    var mDrive = txt.match(/drive\.google\.com\/file\/d\/([a-zA-Z0-9_-]+)/);
    if (mDrive) {
      imgUrl = "https://lh3.googleusercontent.com/d/" + mDrive[1];
    } else if (txt.indexOf("http") === 0) {
      imgUrl = txt;
    }
  } else if (val !== null && typeof val === "object" && typeof val.getContentUrl === "function") {
    try {
      imgUrl = String(val.getContentUrl() || "").trim();
    } catch (e) {
      imgUrl = "";
    }
  }

  if (imgUrl) {
    var safeUrl = imgUrl.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;");
    var html = HtmlService.createHtmlOutput(
      '<div style="font-family:Arial,sans-serif;text-align:center;background:#0f172a;padding:12px;border-radius:8px;">' +
      '<div style="color:#cbd5e1;font-size:12px;margin-bottom:8px;">Cuộn hoặc bấm link mở tab mới nếu ảnh quá dài — <a href="' + safeUrl + '" target="_blank" style="color:#38bdf8;">Mở ảnh gốc ↗</a></div>' +
      '<img src="' + safeUrl + '" style="max-width:100%;max-height:540px;object-fit:contain;border-radius:6px;background:#fff;" />' +
      '</div>'
    ).setWidth(920).setHeight(620);
    SpreadsheetApp.getUi().showModalDialog(html, "Xem ảnh lỗi phóng to — " + cell.getA1Notation());
    return;
  }

  // Fallback khi ảnh dán từ clipboard cục bộ không có public contentUrl
  if (val !== null && typeof val === "object" && !(val instanceof Date)) {
    sh.setRowHeight(cell.getRow(), 320);
    sh.setColumnWidth(cell.getColumn(), 520);
    SpreadsheetApp.getUi().alert(
      "Google Sheets không cho phép lấy URL của ảnh dán trực tiếp từ máy tính để mở Popup, nên script đã tự phóng to ô " +
      cell.getA1Notation() + " lên 520x320px để bạn xem rõ ngay trên bảng!"
    );
  } else {
    SpreadsheetApp.getUi().alert("Ô " + cell.getA1Notation() + " hiện chưa có ảnh hoặc link ảnh nào.");
  }
}

function moRongTatCaDongCoAnh() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var sh = ss.getActiveSheet();
  var cfg = getTabConfig_(sh.getName());
  if (!cfg) {
    SpreadsheetApp.getUi().alert("Hãy đứng trong Tab Tester (1..5) hoặc Tab Dev (6..8) để dùng tính năng này.");
    return;
  }
  var last = sh.getLastRow();
  if (last < cfg.startRow) return;
  var rng = sh.getRange(cfg.startRow, cfg.imgCol, last - cfg.startRow + 1, 1);
  var vals = rng.getValues();
  var formulas = rng.getFormulas();
  var expanded = 0;
  for (var i = 0; i < vals.length; i++) {
    if (isCellImageValue_(vals[i][0], formulas[i][0])) {
      sh.setRowHeight(cfg.startRow + i, 180);
      expanded++;
    }
  }
  SpreadsheetApp.getUi().alert("Đã mở rộng " + expanded + " dòng có ảnh lên 180px trong tab '" + sh.getName() + "'.");
}

function phongToDongDangChon() {
  var sh = SpreadsheetApp.getActiveSheet();
  var r = sh.getActiveRange();
  if (!r) return;
  sh.setRowHeights(r.getRow(), r.getNumRows(), 280);
}

function thuGonDongDangChon() {
  var sh = SpreadsheetApp.getActiveSheet();
  var r = sh.getActiveRange();
  if (!r) return;
  sh.setRowHeights(r.getRow(), r.getNumRows(), 32);
}
