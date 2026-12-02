# -*- coding: utf-8 -*-
"""
Full-Layout Real Chromium Integration Test (Playwright + Real Bundled TypeScript Modules)
Kiểm chứng TRỰC TIẾP trên engine trình duyệt Chromium thật với toàn bộ layout:
- TopHeader có nút "Hiệu ứng: Bật" (`topheader-particle-toggle-btn`) -> Xác minh KHÔNG BAO GIỜ cướp click của bạn "Hiệu"!
- Sidebar có `sidebar-profile-btn`, `nav-forum-btn`, `nav-qgroup-btn`
- Q-Group có ĐỦ 2 bạn tên Hiệu (`dm-1795750080541` Hiệu Huỳnh Hồ Hiệu & `dm-1795576259691` Hieu Huynh)
  + Kiểm tra `executeUnfriend` (Visual Mode + Direct Mode), `executeHuddleCall`
- Forum có bài viết cũ -> Kiểm tra `executeEditPost` (chế độ append giữ nguyên 4 khổ thơ cũ + nối khổ 5),
  `executeLikeAndComment`, `executeSharePost` (chọn đúng Hiệu), `executeOpenProfile`
- Kiểm tra `QuantaNetworkMonitor`: phần tử render chậm 2.3s trong lúc API đang pending -> Live Card nhận cảnh báo mạng chậm + vẫn bấm thành công khi element xuất hiện!
"""

import os
import subprocess
import sys
import tempfile
from playwright.sync_api import sync_playwright

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def bundle_frontend_modules() -> str:
    tmp_entry = os.path.join(ROOT, "scripts", "_tmp_quanta_harness_entry.ts")
    tmp_out = os.path.join(ROOT, "scripts", "_tmp_quanta_harness_bundle.js")
    entry_code = """
import { QuantaDOMOperator } from '../src/services/quantaDOMOperator';
import { QuantaTreeRunner } from '../src/services/quantaTreeRunner';
import { QuantaWorkflowRegistry } from '../src/services/quantaWorkflowRegistry';
import { QuantaForumWorkflows } from '../src/services/quantaForumWorkflows';
import { QuantaSupportBillingWorkflows } from '../src/services/quantaSupportBillingWorkflows';
import { QuantaLecturerWorkflows } from '../src/services/quantaLecturerWorkflows';
import { QuantaDirectExecutor } from '../src/services/quantaDirectExecutor';
import { quantaUIDispatcher } from '../src/services/quantaUIDispatcher';
import { executeVirtualHandActions } from '../src/components/copilot/copilotUIDriver';

(window as any).QuantaTestHarness = {
  QuantaDOMOperator,
  QuantaTreeRunner,
  QuantaWorkflowRegistry,
  QuantaForumWorkflows,
  QuantaSupportBillingWorkflows,
  QuantaLecturerWorkflows,
  QuantaDirectExecutor,
  quantaUIDispatcher,
  executeVirtualHandActions,
};
"""
    with open(tmp_entry, "w", encoding="utf-8") as f:
        f.write(entry_code)

    cmd = [
        "node",
        "-e",
        (
            "const esbuild = require('esbuild');"
            f"esbuild.buildSync({{ entryPoints: [{tmp_entry!r}], bundle: true, platform: 'browser', format: 'iife', outfile: {tmp_out!r} }});"
        ),
    ]
    res = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"esbuild failed:\n{res.stderr}\n{res.stdout}")
    return tmp_entry, tmp_out


FULL_APP_HTML = """<!DOCTYPE html>
<html lang="vi">
<head><meta charset="utf-8"><title>Quanta Full Layout Test</title>
<style>
  body { margin: 0; font-family: sans-serif; display: flex; flex-direction: column; height: 100vh; }
  header { height: 50px; background: #fff; border-bottom: 1px solid #ddd; display: flex; align-items: center; justify-content: space-between; padding: 0 16px; }
  .layout { display: flex; flex: 1; }
  aside { width: 220px; background: #f8fafc; border-right: 1px solid #ddd; padding: 12px; }
  main { flex: 1; padding: 16px; position: relative; }
  .fixed.inset-0 { position: fixed; inset: 0; background: rgba(0,0,0,0.4); display: flex; align-items: center; justify-content: center; }
</style>
</head>
<body>
  <!-- 1. TOP HEADER WITH THE INFAMOUS "Hiệu ứng: Bật" BUTTON -->
  <header>
    <div>QuizGen AI Logo</div>
    <button type="button" data-testid="topheader-particle-toggle-btn" onclick="window.__topHeaderParticleClicks++">
      <span>Hiệu ứng: Bật</span>
    </button>
  </header>

  <div class="layout">
    <!-- 2. SIDEBAR -->
    <aside>
      <button type="button" data-testid="nav-forum-btn" onclick="window.switchScreen('forum')">Diễn đàn</button>
      <button type="button" data-testid="nav-qgroup-btn" onclick="window.switchScreen('qgroup')">Hội nhóm Q-Group</button>
      <button type="button" data-testid="nav-support-btn" onclick="window.switchScreen('support')">Hỗ trợ &amp; FAQ</button>
      <button type="button" data-testid="sidebar-billing-btn" onclick="window.openBillingModal()">Gói cước</button>
      <button type="button" data-testid="sidebar-profile-btn" onclick="window.openProfileModal()">Hồ sơ cá nhân</button>
    </aside>

    <!-- 3. MAIN WORKSPACE -->
    <main id="workspace-main"></main>
  </div>

  <!-- 4. COPILOT CHAT PANEL (MUST BE IGNORED BY SCOPED SEARCH) -->
  <div data-quanta-copilot-panel="true" style="position:fixed;right:16px;bottom:16px;width:300px;background:#fff;border:1px solid #ccc;padding:8px;">
    <button type="button">Hủy kết bạn với Hiệu</button>
  </div>

  <div id="modal-root"></div>

  <script>
    window.__topHeaderParticleClicks = 0;
    window.__events = [];
    window.__currentScreen = 'forum';
    window.__selectedGroupId = null;
    window.__delayedQGroupMount = false;

    window.switchScreen = function(screen) {
      window.__currentScreen = screen;
      window.__events.push('nav:' + screen);
      if (screen === 'qgroup') {
        renderQGroup();
      } else if (screen === 'forum') {
        renderForum();
      } else if (screen === 'support') {
        renderSupport();
      } else if (screen === 'review') {
        renderReview();
      } else if (screen === 'bank') {
        renderBank();
      }
    };

    function renderReview() {
      const main = document.getElementById('workspace-main');
      main.innerHTML = `
        <div data-testid="review-main-workspace">
          <button type="button" data-testid="review-batch-approve-btn" onclick="window.__events.push('review_approve_all')">Chốt nhanh tất cả</button>
          <button type="button" data-testid="review-proceed-export-btn" onclick="window.__events.push('review_proceed_bank')">Chuyển sang Bước 4</button>
        </div>
      `;
    }

    function renderBank() {
      const main = document.getElementById('workspace-main');
      main.innerHTML = `
        <div data-testid="qbank-main-workspace">
          <div data-testid="qbank-studio-header">
            <button type="button" data-testid="qbank-header-export-pdf-btn" onclick="window.__events.push('qbank_export_pdf')">Xuất PDF OMR</button>
            <button type="button" data-testid="qbank-header-saved-exams-btn" onclick="window.__events.push('qbank_open_saved')">Kho đề đã sinh</button>
          </div>
        </div>
      `;
    }

    function renderSupport() {
      const main = document.getElementById('workspace-main');
      main.innerHTML = `
        <div data-testid="support-main-screen">
          <button type="button" data-testid="support-tab-faq-btn" onclick="window.switchSupportTab('faq')">Cẩm nang FAQ</button>
          <button type="button" data-testid="support-tab-my-tickets-btn" onclick="window.switchSupportTab('my_tickets')">Phiếu của tôi</button>
          <button type="button" data-testid="support-tab-create-ticket-btn" onclick="window.switchSupportTab('create_ticket')">Tạo phiếu mới</button>
          <div id="support-tab-body"><input type="text" data-testid="support-faq-search-input" /></div>
        </div>
      `;
    }

    window.switchSupportTab = function(tab) {
      window.__events.push('support_tab:' + tab);
      const body = document.getElementById('support-tab-body');
      if (tab === 'create_ticket') {
        body.innerHTML = `
          <input type="text" data-testid="support-ticket-subject-input" id="sup-subj" />
          <textarea data-testid="support-ticket-description-input" id="sup-desc"></textarea>
          <button type="button" data-testid="support-ticket-submit-btn">Gửi phiếu hỗ trợ</button>
        `;
      } else if (tab === 'faq') {
        body.innerHTML = `<input type="text" data-testid="support-faq-search-input" />`;
      } else {
        body.innerHTML = `<div>Danh sách ticket</div>`;
      }
    };

    function renderQGroup() {
      const main = document.getElementById('workspace-main');
      main.innerHTML = '<div data-testid="qgroup-sidebar"><p>Đang tải...</p></div><div id="qgroup-chat-area"></div>';
      const delayMs = window.__delayedQGroupMount ? 2300 : 10;
      setTimeout(() => {
        const sb = main.querySelector('[data-testid="qgroup-sidebar"]');
        if (!sb) return;
        sb.innerHTML = `
          <div data-conversation-item="true" data-group-id="dm-1795576259691" data-partner-email="hieuhieu22112005@gmail.com" onclick="window.selectQGroup('dm-1795576259691', 'Hieu Huynh', 'hieuhieu22112005@gmail.com')">Hieu Huynh</div>
          <div data-conversation-item="true" data-group-id="dm-1795750080541" data-partner-email="hieuhhh2228@ut.edu.vn" onclick="window.selectQGroup('dm-1795750080541', 'Hiệu Huỳnh Hồ Hiệu', 'hieuhhh2228@ut.edu.vn')">Hiệu Huỳnh Hồ Hiệu</div>
        `;
      }, delayMs);
    }

    window.selectQGroup = function(id, name, email) {
      window.__selectedGroupId = id;
      window.__events.push('select_qgroup:' + id);
      const area = document.getElementById('qgroup-chat-area');
      area.innerHTML = `
        <div class="p-3 border-b"><span>Sidebar Header Trap</span></div>
        <div class="border-b" data-testid="qgroup-chat-header">
          <h3 data-testid="chat-header-title" class="text-sm">${name}</h3>
          <button type="button" data-testid="qgroup-header-huddle-btn" onclick="window.__events.push('huddle:' + '${id}')"><div class="relative">Huddle</div></button>
          <div class="relative" data-testid="qgroup-header-menu-wrapper">
            <button type="button" data-testid="chat-header-menu" onclick="window.toggleChatHeaderMenu('${name}', '${email}')">⋮</button>
            <div id="chat-header-dropdown"></div>
          </div>
        </div>
        <div class="composer">
          <textarea data-testid="qgroup-composer-message-input" id="qg-msg-input"></textarea>
          <button type="button" data-testid="qgroup-composer-send-btn" onclick="window.__events.push('qg_msg_sent:' + '${id}:' + document.getElementById('qg-msg-input').value)">Gửi</button>
        </div>
      `;
    };

    window.toggleChatHeaderMenu = function(name, email) {
      const dd = document.getElementById('chat-header-dropdown');
      if (dd.innerHTML) { dd.innerHTML = ''; return; }
      dd.innerHTML = `
        <div class="shadow-2xl animate-fadeIn" data-testid="qgroup-header-menu-dropdown">
          <button type="button" data-action="unfriend" data-testid="chat-header-unfriend-btn" onclick="window.openUnfriendModal('${name}', '${email}')">Hủy kết bạn</button>
        </div>
      `;
    };

    window.openUnfriendModal = function(name, email) {
      document.getElementById('chat-header-dropdown').innerHTML = '';
      document.getElementById('modal-root').innerHTML = `
        <div class="fixed inset-0" role="dialog">
          <p>Xác nhận hủy kết bạn với ${name}?</p>
          <button type="button" data-testid="confirm-modal-btn" onclick="window.confirmUnfriend('${email}')">Hủy kết bạn</button>
        </div>
      `;
    };

    window.confirmUnfriend = function(email) {
      window.__events.push('unfriend_confirmed:' + email);
      document.getElementById('modal-root').innerHTML = '';
    };

    function renderForum() {
      const main = document.getElementById('workspace-main');
      main.innerHTML = `
        <button type="button" data-testid="create-post-btn" onclick="window.__events.push('open_create')">Tạo thảo luận</button>
        <main data-testid="forum-main-feed">
          <article data-post-id="post-999" data-testid="forum-post-card">
            <div class="relative">
              <button type="button" data-testid="post-options-btn" onclick="window.togglePostMenu('post-999')">⋮</button>
              <div id="post-menu-post-999"></div>
            </div>
            <h2 data-testid="forum-post-title">Bài thơ tri ân người thầy</h2>
            <p id="post-content-post-999">Khổ 1: Bảng đen phấn trắng.\nKhổ 2: Tri thức chắp cánh.</p>
            <button type="button" data-testid="forum-post-like-btn" onclick="window.__events.push('like:post-999')">0</button>
            <button type="button" data-testid="forum-post-comment-toggle-btn" onclick="window.toggleComments('post-999')">0 phản hồi</button>
            <button type="button" data-testid="forum-post-share-btn" onclick="window.openShareModal('post-999')">Chia sẻ vào QGroup</button>
            <div id="comments-post-999"></div>
          </article>
        </main>
      `;
    }

    window.togglePostMenu = function(postId) {
      const el = document.getElementById('post-menu-' + postId);
      if (el.innerHTML) { el.innerHTML = ''; return; }
      el.innerHTML = `
        <div class="shadow-lg">
          <button type="button" data-testid="forum-post-edit-btn" onclick="window.openEditModal('${postId}')">Chỉnh sửa chủ đề</button>
          <button type="button" data-testid="post-delete-btn" onclick="window.__events.push('delete_click')">Xóa chủ đề</button>
        </div>
      `;
    };

    window.openEditModal = function(postId) {
      document.getElementById('post-menu-' + postId).innerHTML = '';
      const existing = document.getElementById('post-content-' + postId).innerText;
      document.getElementById('modal-root').innerHTML = `
        <div class="fixed inset-0" data-testid="forum-edit-modal" role="dialog">
          <input type="text" data-testid="forum-edit-title-input" value="Bài thơ tri ân người thầy" />
          <textarea data-testid="forum-edit-content-input"></textarea>
          <button type="button" data-testid="forum-edit-save-btn" onclick="window.saveEditModal('${postId}')">Lưu thay đổi</button>
        </div>
      `;
      document.querySelector('[data-testid="forum-edit-content-input"]').value = existing;
    };

    window.saveEditModal = function(postId) {
      const val = document.querySelector('[data-testid="forum-edit-content-input"]').value;
      window.__savedEditContent = val;
      document.getElementById('post-content-' + postId).innerText = val;
      document.getElementById('modal-root').innerHTML = '';
      window.__events.push('edit_saved:' + postId);
    };

    window.toggleComments = function(postId) {
      const c = document.getElementById('comments-' + postId);
      if (c.innerHTML) { c.innerHTML = ''; return; }
      c.innerHTML = `
        <input type="text" data-testid="forum-comment-input" value="" />
        <button type="button" data-testid="forum-comment-submit-btn" onclick="window.submitComment('${postId}')">Gửi</button>
      `;
    };

    window.submitComment = function(postId) {
      const txt = document.querySelector('[data-testid="forum-comment-input"]').value;
      window.__events.push('comment_sent:' + postId + ':' + txt);
    };

    window.openShareModal = function(postId) {
      document.getElementById('modal-root').innerHTML = `
        <div class="fixed inset-0" data-testid="forum-share-modal" role="dialog">
          <input type="text" data-testid="forum-share-search-input" />
          <div data-testid="forum-share-recipient-item" data-share-recipient="true" data-group-id="dm-1795750080541" data-partner-email="hieuhhh2228@ut.edu.vn" onclick="window.__sharePicked='dm-1795750080541'">Hiệu Huỳnh Hồ Hiệu</div>
          <input type="text" data-testid="forum-share-note-input" />
          <button type="button" data-testid="forum-share-submit-btn" onclick="window.__events.push('share_sent:' + window.__sharePicked); document.getElementById('modal-root').innerHTML=''">Gửi vào chat</button>
        </div>
      `;
    };

    window.openProfileModal = function() {
      document.getElementById('modal-root').innerHTML = `
        <div class="fixed inset-0" data-testid="profile-modal" role="dialog">
          <button type="button" data-testid="profile-avatar-upload-btn">Thay đổi ảnh</button>
        </div>
      `;
      window.__events.push('profile_modal_opened');
    };

    window.openBillingModal = function() {
      document.getElementById('modal-root').innerHTML = `
        <div class="fixed inset-0" data-testid="sidebar-account-modal" role="dialog">
          <button type="button" data-testid="sidebar-modal-profile-tab">Hồ Sơ</button>
          <button type="button" data-testid="sidebar-modal-billing-tab">Lịch Sử Mua Gói</button>
          <button type="button" data-testid="billing-open-pricing-btn" onclick="window.openPricingModal()">Nâng cấp / Gia hạn gói</button>
        </div>
      `;
      window.__events.push('billing_modal_opened');
    };

    window.openPricingModal = function() {
      document.getElementById('modal-root').innerHTML = `
        <div class="fixed inset-0" data-testid="pricing-modal" role="dialog">
          <button type="button" data-testid="pricing-select-pro_month-btn" onclick="window.openPaymentQRModal('PRO_MONTH')">Nâng Cấp Tháng</button>
          <button type="button" data-testid="pricing-select-pro_year-btn" onclick="window.openPaymentQRModal('PRO_YEAR')">Nâng Cấp Năm</button>
          <button type="button" data-testid="pricing-close-btn" onclick="document.getElementById('modal-root').innerHTML=''">Đóng</button>
        </div>
      `;
      window.__events.push('pricing_modal_opened');
    };

    window.openPaymentQRModal = function(plan) {
      document.getElementById('modal-root').innerHTML = `
        <div class="fixed inset-0" data-testid="payment-qr-modal" role="dialog">
          <span>VietQR ${plan}</span>
          <button type="button" data-testid="payment-qr-close-btn" onclick="document.getElementById('modal-root').innerHTML=''">Đóng</button>
        </div>
      `;
      window.__events.push('payment_qr_opened:' + plan);
    };

    renderForum();
  </script>
</body>
</html>
"""


def run_tests():
    tmp_entry, tmp_out = bundle_frontend_modules()
    try:
        with open(tmp_out, "r", encoding="utf-8") as f:
            bundle_js = f.read()

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1920, "height": 1080})
            page.on("pageerror", lambda err: print(f"[PAGEERROR] {err}", file=sys.stderr))
            page.route(
                "http://quanta.local/**",
                lambda route: route.fulfill(
                    status=200,
                    content_type="text/html; charset=utf-8",
                    body=FULL_APP_HTML,
                ),
            )
            page.goto("http://quanta.local/")
            page.add_script_tag(content=bundle_js)

            # Đăng ký NAVIGATE_SCREEN handler trên QuantaUIDispatcher giống QuantaUIBridge
            page.evaluate("""() => {
              const H = window.QuantaTestHarness;
              H.quantaUIDispatcher.register('NAVIGATE_SCREEN', (payload) => {
                window.switchScreen(payload.screen);
              });
              H.QuantaDOMOperator.setVisualMode(true);
            }""")

            # TEST 1: Unfriend "Hiệu Huỳnh Hồ Hiệu" từ Forum (có nút "Hiệu ứng: Bật" trên TopHeader!)
            res_unfriend = page.evaluate("""async () => {
              const H = window.QuantaTestHarness;
              return await H.QuantaWorkflowRegistry.executeUnfriend('Hiệu', undefined, 'dm-1795750080541');
            }""")
            assert res_unfriend is True, f"Expected executeUnfriend=True, got {res_unfriend}"
            top_clicks = page.evaluate("window.__topHeaderParticleClicks")
            events = page.evaluate("window.__events")
            assert top_clicks == 0, f"TopHeader particle button was hijacked! clicks={top_clicks}"
            assert "select_qgroup:dm-1795750080541" in events, f"Did not select exact Hiệu dm: {events}"
            assert "unfriend_confirmed:hieuhhh2228@ut.edu.vn" in events, f"Unfriend confirm not clicked: {events}"
            print("[PASS 1] Unfriend scoped execution with TopHeader 'Hiệu ứng: Bật' present -> 0 hijacks!")

            # TEST 2: Huddle Call on Q-Group
            res_huddle = page.evaluate("""async () => {
              const H = window.QuantaTestHarness;
              return await H.QuantaWorkflowRegistry.executeHuddleCall('Hiệu Huỳnh Hồ Hiệu', undefined, 'dm-1795750080541');
            }""")
            assert res_huddle is True
            events = page.evaluate("window.__events")
            assert "huddle:dm-1795750080541" in events, f"Huddle not triggered: {events}"
            print("[PASS 2] Huddle call clicked [data-testid='qgroup-header-huddle-btn'] cleanly!")

            # TEST 3: Slow-Network MutationObserver Warning + Delayed Mount Recovery (2.3s delay)
            page.evaluate("window.__events = []; window.__delayedQGroupMount = true; window.switchScreen('forum');")
            res_slow = page.evaluate("""async () => {
              const H = window.QuantaTestHarness;
              window.__slowWarnings = [];
              H.QuantaDOMOperator.setVisualMode(false);
              return await H.QuantaWorkflowRegistry.executeUnfriend('Hiệu Huỳnh Hồ Hiệu', (steps) => {
                steps.forEach(s => { if (s.label.includes('chậm') || s.label.includes('cập nhật')) window.__slowWarnings.push(s.label); });
              }, 'dm-1795750080541');
            }""")
            assert res_slow is True, "Delayed Q-Group mount should still succeed via MutationObserver"
            slow_warns = page.evaluate("window.__slowWarnings")
            assert len(slow_warns) >= 1, f"Expected slow-network live status update on Live Card >2s, got {slow_warns}"
            print(f"[PASS 3] Slow-network watcher emitted live status: {slow_warns[0]}")

            # TEST 4: Forum Edit Post (APPEND mode preserves old verses!)
            page.evaluate("window.__events = []; window.switchScreen('forum'); window.QuantaTestHarness.QuantaDOMOperator.setVisualMode(true);")
            res_edit = page.evaluate("""async () => {
              const H = window.QuantaTestHarness;
              return await H.QuantaForumWorkflows.executeEditPost({
                postId: 'post-999',
                mode: 'append',
                content: 'Khổ 3: Ngẩng đầu bước hiên ngang!'
              });
            }""")
            assert res_edit is True
            saved_txt = page.evaluate("window.__savedEditContent")
            assert "Khổ 1: Bảng đen phấn trắng." in saved_txt and "Khổ 3: Ngẩng đầu bước hiên ngang!" in saved_txt, (
                f"Append mode lost old content! got: {saved_txt}"
            )
            print("[PASS 4] Forum Edit Post (append mode) preserved old poem and appended new verse!")

            # TEST 5: Forum Like + Comment
            res_lc = page.evaluate("""async () => {
              const H = window.QuantaTestHarness;
              return await H.QuantaForumWorkflows.executeLikeAndComment({
                postId: 'post-999',
                commentText: 'Bài thơ rất hay ạ!'
              });
            }""")
            assert res_lc is True
            events = page.evaluate("window.__events")
            assert "like:post-999" in events
            assert "comment_sent:post-999:Bài thơ rất hay ạ!" in events
            print("[PASS 5] Forum Like & Comment worked end-to-end!")

            # TEST 6: Forum Share Post to specific recipient ID
            res_share = page.evaluate("""async () => {
              const H = window.QuantaTestHarness;
              return await H.QuantaForumWorkflows.executeSharePost({
                postId: 'post-999',
                recipientId: 'dm-1795750080541',
                note: 'Kính mời Thầy Hiệu xem bài ạ'
              });
            }""")
            assert res_share is True
            events = page.evaluate("window.__events")
            assert "share_sent:dm-1795750080541" in events
            print("[PASS 6] Forum Share Post selected exact recipient ID and sent!")

            # TEST 7: Open Profile Modal & locate avatar upload button
            res_prof = page.evaluate("""async () => {
              const H = window.QuantaTestHarness;
              return await H.QuantaForumWorkflows.executeOpenProfile();
            }""")
            assert res_prof is True
            events = page.evaluate("window.__events")
            assert "profile_modal_opened" in events
            print("[PASS 7] Open Profile Modal & locate avatar upload button passed!")

            # TEST 8: Tree Runner Billing -> Pricing -> Select PRO_YEAR -> PaymentQRModal
            page.evaluate("document.getElementById('modal-root').innerHTML = ''; window.__events = [];")
            res_pricing = page.evaluate("""async () => {
              const H = window.QuantaTestHarness;
              return await H.QuantaSupportBillingWorkflows.executeOpenPricing({ planCode: 'PRO_YEAR' });
            }""")
            assert res_pricing is True
            events = page.evaluate("window.__events")
            assert "billing_modal_opened" in events
            assert "pricing_modal_opened" in events
            assert "payment_qr_opened:PRO_YEAR" in events
            print("[PASS 8] Tree Runner walked Billing -> Pricing -> PRO_YEAR -> VietQR Modal cleanly!")

            # TEST 9: Support Center Tab & Form Prefill via Address Map
            page.evaluate("document.getElementById('modal-root').innerHTML = ''; window.__events = [];")
            res_sup = page.evaluate("""async () => {
              const H = window.QuantaTestHarness;
              return await H.QuantaSupportBillingWorkflows.executeSupportTab({
                tab: 'create_ticket',
                title: 'Lệch lề phiếu OMR',
                description: 'Khi xuất PDF OMR dòng cuối bị sát mép.'
              });
            }""")
            assert res_sup is True
            subj_val = page.evaluate("document.getElementById('sup-subj').value")
            desc_val = page.evaluate("document.getElementById('sup-desc').value")
            assert "Lệch lề phiếu OMR" in subj_val and "sát mép" in desc_val
            print("[PASS 9] Support Center navigation, tab switch, and ticket prefill passed!")

            # TEST 10: Q-Group Send Message to exact Hiệu ID without TopHeader hijack
            page.evaluate("document.getElementById('modal-root').innerHTML = ''; window.__events = []; window.switchScreen('forum');")
            res_qg_msg = page.evaluate("""async () => {
              const H = window.QuantaTestHarness;
              return await H.QuantaLecturerWorkflows.executeSendQGroupMessage({
                targetId: 'dm-1795750080541',
                targetName: 'Hiệu Huỳnh Hồ Hiệu',
                message: 'Em gửi Thầy lịch họp bộ môn 9h sáng mai ạ'
              });
            }""")
            assert res_qg_msg is True
            events = page.evaluate("window.__events")
            assert "qg_msg_sent:dm-1795750080541:Em gửi Thầy lịch họp bộ môn 9h sáng mai ạ" in events, f"Message not sent: {events}"
            print("[PASS 10] Q-Group Send Message clicked exact friend ID, typed, and sent!")

            # TEST 11: Review Workspace batch approve workflow
            res_rev = page.evaluate("""async () => {
              const H = window.QuantaTestHarness;
              return await H.QuantaLecturerWorkflows.executeReviewAction({ reviewAction: 'approve_all' });
            }""")
            assert res_rev is True
            events = page.evaluate("window.__events")
            assert "review_approve_all" in events
            print("[PASS 11] Review Workspace navigated & batch approved via Address Map!")

            # TEST 12: Question Bank export PDF OMR workflow
            res_bank = page.evaluate("""async () => {
              const H = window.QuantaTestHarness;
              return await H.QuantaLecturerWorkflows.executeQuestionBankAction({ bankAction: 'export', format: 'pdf' });
            }""")
            assert res_bank is True
            events = page.evaluate("window.__events")
            assert "qbank_export_pdf" in events
            print("[PASS 12] Question Bank navigated & triggered Export PDF OMR cleanly!")

            # TEST 13: Multi-Step sequential executeVirtualHandActions (does NOT stop at step 1!)
            page.evaluate("""() => {
              window.__events = [];
              window.switchScreen('review');
            }""")
            res_multi = page.evaluate("""async () => {
              const H = window.QuantaTestHarness;
              H.QuantaDOMOperator.setVisualMode(false);
              window.__multiWorkflowEvents = [];
              const onWf = (e) => window.__multiWorkflowEvents.push(e.detail);
              window.addEventListener('quanta:workflow-update', onWf);
              const ok = await H.executeVirtualHandActions({
                userText: 'duyệt hết câu hỏi rồi sang Bước 4 xuất PDF',
                currentScreen: 'review',
                onNavigate: (scr) => window.switchScreen(scr),
                structuredActions: [
                  { type: 'virtual_hands', data: { actionType: 'click', targetScreen: 'review', targetName: 'review-batch-approve-btn', payload: {} } },
                  { type: 'virtual_hands', data: { actionType: 'navigate', targetScreen: 'bank', payload: {} } },
                  { type: 'virtual_hands', data: { actionType: 'click', targetScreen: 'bank', targetName: 'qbank-header-export-pdf-btn', payload: {} } }
                ]
              });
              window.removeEventListener('quanta:workflow-update', onWf);
              return ok;
            }""")
            assert res_multi is True, "Multi-step executeVirtualHandActions should execute all 3 steps!"
            events = page.evaluate("window.__events")
            assert "review_approve_all" in events and "nav:bank" in events and "qbank_export_pdf" in events, (
                f"Expected full 3-step sequence in events, got {events}"
            )
            multi_wf = page.evaluate("window.__multiWorkflowEvents")
            assert any(w.get("status") == "completed" and w.get("totalSteps") == 3 for w in multi_wf), (
                f"Expected completed 3-step Live Card update, got {multi_wf}"
            )
            print("[PASS 13] Multi-step executeVirtualHandActions executed 3 steps sequentially without stopping at step 1!")

            # TEST 14: Universal Primitives: setAddressValue (select/range/checkbox) + selectDynamicItem (data-doc-id) + waitForTarget
            page.evaluate("""() => {
              window.__events = [];
              const main = document.getElementById('workspace-main');
              window.switchScreen('support');
              const tabBtn = document.querySelector('[data-testid="support-tab-create-ticket-btn"]');
              if (tabBtn) tabBtn.click();
              const host = document.createElement('div');
              host.innerHTML = `
                <select data-testid="support-ticket-category-select">
                  <option value="other">Khác</option>
                  <option value="exam">Lỗi Sinh đề AI</option>
                </select>
                <div data-doc-id="tb-072" style="padding:8px;cursor:pointer;" onclick="window.__events.push('picked:tb-072')">
                  Giáo trình Pháp luật Đại cương
                </div>
              `;
              main.appendChild(host);
            }""")
            res_univ = page.evaluate("""async () => {
              const H = window.QuantaTestHarness;
              const okSelect = await H.executeVirtualHandActions({
                userText: 'chọn phân hệ Sinh đề AI rồi chọn giáo trình Pháp luật',
                currentScreen: 'support',
                structuredActions: [
                  { type: 'virtual_hands', data: { actionType: 'set_value', targetName: 'support-ticket-category-select', payload: { value: 'Sinh đề AI' } } },
                  { type: 'virtual_hands', data: { actionType: 'select_item', targetName: 'document', payload: { itemId: 'tb-072' } } },
                  { type: 'virtual_hands', data: { actionType: 'wait_for', payload: { selector: '[data-testid="support-ticket-category-select"]', timeoutMs: 2000 } } }
                ]
              });
              const selectedVal = document.querySelector('[data-testid="support-ticket-category-select"]').value;
              return { okSelect, selectedVal };
            }""")
            assert res_univ["okSelect"] is True, f"Universal primitives failed: {res_univ}"
            assert res_univ["selectedVal"] == "exam", f"Expected select value 'exam', got {res_univ}"
            events = page.evaluate("window.__events")
            assert "picked:tb-072" in events, f"Expected selectDynamicItem click on tb-072, got {events}"
            print("[PASS 14] Universal Primitives (set_value + select_item + wait_for) verified in Chromium!")

            browser.close()
        print("\nALL 14 FULL-LAYOUT CHROMIUM PLAYWRIGHT TESTS PASSED 100%!")
    finally:
        for f in (tmp_entry, tmp_out):
            if os.path.exists(f):
                os.remove(f)


if __name__ == "__main__":
    run_tests()
