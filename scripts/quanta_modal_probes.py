# -*- coding: utf-8 -*-
"""
Đợt 7/8 — Thứ tự ưu tiên modal/overlay đang mở trên màn hình để bơm `openModalId` trung thực
như FE snapshot thật (`quanta_pipeline_driver.py` import danh sách này để giữ < 400 dòng).
"""

from __future__ import annotations

from typing import List, Tuple

OPEN_MODAL_PROBES: List[Tuple[str, str]] = [
    # Copilot / Confirm overlays (top z-index)
    ("copilot.confirm_modal", "quanta-confirm-modal"),
    ("qgroup.confirm_modal", "confirm-modal-btn"),
    # Global Lightbox / Public Profile / Account & Billing modals
    ("public_profile.modal", "public-profile-close-btn"),
    ("profile.revoke_confirm_modal", "profile-revoke-confirm-modal"),
    ("profile.modal", "profile-modal"),
    ("payment_qr.modal", "payment-qr-modal"),
    ("pricing.modal", "pricing-modal"),
    ("billing.modal", "sidebar-account-modal"),
    ("lightbox.modal", "lightbox-close-btn"),
    # Document Preview modals
    ("docpreview.office_modal", "docpreview-office-modal"),
    ("docpreview.pdf_modal", "docpreview-pdf-modal"),
    ("docpreview.excel_modal", "docpreview-excel-modal"),
    ("docpreview.image_modal", "docpreview-image-modal"),
    ("docpreview.quicklook_modal", "docpreview-quicklook-modal"),
    # Auth modal
    ("auth.unlock_support_modal", "login-unlock-support-modal"),
    # Forum modals (Đợt 7)
    ("forum.delete_confirm_modal", "forum-confirm-delete-btn"),
    ("forum.edit_modal", "forum-edit-modal"),
    ("forum.share_modal", "forum-share-modal"),
    ("forum.composer_modal", "forum-composer-title-input"),
    # Q-Group modals (Đợt 5)
    ("qgroup.study_settings_modal", "qgroup-study-settings-modal"),
    ("qgroup.study_history_modal", "study-history-modal"),
    ("qgroup.live_monitor_modal", "lecturer-live-monitor-modal"),
    ("qgroup.invite_link_modal", "group-invite-link-modal"),
    ("qgroup.study_create_modal", "qgroup-study-modal"),
    ("qgroup.settings_modal", "qgroup-settings-close-btn"),
    ("qgroup.details_modal", "qgroup-details-close-btn"),
    ("qgroup.transfer_owner_modal", "qgroup-transfer-close-btn"),
    ("qgroup.create_group_modal", "qgroup-create-tab-create-btn"),
    ("qgroup.friend_modal", "qgroup-friend-search-input"),
    ("qgroup.direct_add_modal", "qgroup-direct-add-search-input"),
    ("qgroup.textbook_picker_modal", "qgroup-textbook-search-input"),
    ("qgroup.lightbox_modal", "qgroup-lightbox-top-close-btn"),
    ("qgroup.huddle_call_modal", "qgroup-huddle-leave-btn"),
    ("qgroup.huddle_mini_bar", "qgroup-huddle-mini-bar"),
    # Exam 4-Step modals (Đợt 6)
    ("textbook.ocr_confirm_modal", "textbook-ocr-confirm-modal"),
    ("textbook.appeal_modal", "textbook-appeal-modal"),
    ("textbook.report_modal", "textbook-report-modal"),
    ("textbook.lineage_modal", "textbook-lineage-modal"),
    ("textbook.inspect_modal", "textbook-inspect-modal"),
    ("textbook.share_email_modal", "textbook-share-email-modal"),
    ("textbook.dedup_modal", "textbook-dedup-modal"),
    ("aigen.assign_study_modal", "assign-study-group-modal"),
    ("aigen.history_preview_modal", "aigen-history-preview-modal"),
    ("aigen.blueprint_modal", "aigen-blueprint-modal"),
    ("aigen.library_modal", "aigen-library-modal"),
    ("aigen.progress_modal", "aigen-progress-modal"),
    ("diagram.modal", "diagram-studio-modal"),
    ("snipper.modal", "snipper-modal"),
    ("qbank.export_modal", "qbank-export-modal"),
    ("qbank.saved_exams_modal", "qbank-saved-exams-modal"),
    ("qbank.question_detail_modal", "qbank-detail-modal"),
    ("qbank.section_structure", "qbank-structure-modal"),
]
