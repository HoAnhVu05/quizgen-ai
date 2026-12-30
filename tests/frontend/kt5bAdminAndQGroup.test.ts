import { describe, expect, it } from 'vitest';
import fs from 'node:fs';
import path from 'node:path';

const read = (rel: string) => fs.readFileSync(path.resolve(process.cwd(), rel), 'utf8');

describe('KT-5B: Q-Group refriend banner, Moderation modal & Admin Overview/Infra redesign', () => {
  it('Q-Group refriend banner handles pending/accept/optimistic states and routes student DMs properly', () => {
    const banner = read('src/components/qgroup/UnfriendedDmBanner.tsx');
    expect(banner).toContain('qgroup-dm-unfriended-banner');
    expect(banner).toContain('qgroup-dm-refriend-btn');
    expect(banner).toContain('qgroup-dm-accept-refriend-btn');
    expect(banner).toContain('Đã gửi lời mời (Chờ duyệt)');
    expect(banner).toContain('Đang gửi...');
    expect(banner).toContain('Chấp nhận kết bạn');

    const qgroup = read('src/components/QGroupScreen.tsx');
    expect(qgroup).toContain('const isStuTarget = isStuDm || isStudentTargetEmail(target);');
    expect(qgroup).toContain('refriendState={activeRefriendState}');
    expect(qgroup).toContain('onAcceptRefriend=');
  });

  it('ModerationViolationModal enforces unified 2-block layout without fake page 1 fallback', () => {
    const modal = [
      read('src/components/common/ModerationViolationModal.tsx'),
      read('src/components/common/ModerationEvidenceList.tsx'),
    ].join('\n');
    expect(modal).toContain('Lý do chặn:');
    expect(modal).toContain('strikeNotice');
    expect(modal).toContain('Bằng chứng thực tế');
    expect(modal).toContain('Chưa có tọa độ trang tự động cho tệp kiểm duyệt cũ');
    expect(modal).toContain('Mở xem tệp PDF gốc');
    expect(modal).not.toContain('Nội dung trích xuất trực tiếp (.docx — không tự tải về máy)');
  });

  it('Admin Overview removes duplicate telemetry tiles/services grid and lists only real Gemini models', () => {
    const overview = read('src/components/admin/overview/AdminOverviewTab.tsx');
    const controls = read('src/components/admin/overview/AdminSystemControlsCard.tsx');
    const charts = read('src/components/admin/AdminExecutiveCharts.tsx');
    const actionBar = read('src/components/admin/overview/AdminActionCenterBar.tsx');

    expect(overview).toContain('AdminActionCenterBar');
    expect(overview).toContain('AdminSystemControlsCard');
    expect(overview).not.toContain('Trạng thái các dịch vụ hệ thống');
    expect(overview).not.toContain('admin-overview-sync-all-btn');

    expect(actionBar).toContain('Không có tác vụ tồn đọng');

    expect(charts).not.toContain('telemetryTiles');
    expect(charts).not.toContain('admin-telemetry-tile-');
    expect(charts).toContain('admin-overview-open-audit-btn');

    expect(controls).toContain('gemini-3-flash-preview');
    expect(controls).toContain('gemini-2.5-flash');
    expect(controls).toContain('gemini-2.5-pro');
    expect(controls).toContain('gemini-3.1-flash-lite-preview');
    expect(controls).not.toContain('claude-3-5-sonnet');
    expect(controls).not.toContain('local-ollama');
  });

  it('Admin Infra & Services tab splits into 3 clean sub-tabs with coreInfra and updated RAG tech labels', () => {
    const tabContent = read('src/components/admin/portal/AdminPortalTabContent.tsx');
    const servicesTab = read('src/components/admin/AdminServicesTab.tsx');
    const pipelineTab = read('src/components/admin/AdminPipelineTab.tsx');
    const infraView = read('src/components/admin/infra/AdminPipelineAndWorkerView.tsx');
    const coreStrip = read('src/components/admin/infra/AdminCoreInfraStrip.tsx');

    expect(tabContent).toContain('admin-subtab-services-infra-btn');
    expect(tabContent).toContain('admin-subtab-services-pipeline-btn');
    expect(tabContent).toContain('admin-subtab-services-lms-btn');
    expect(tabContent).toContain('AdminMoodleInstitutionsPanel');
    expect(tabContent).toContain('AdminPipelineAndWorkerView');

    expect(servicesTab).toContain('AdminCoreInfraStrip');
    expect(servicesTab).toContain('E5 Đa ngữ INT8 · PostgreSQL');
    expect(servicesTab).not.toContain('AdminWorkerPanel');
    expect(servicesTab).not.toContain('AdminMoodleInstitutionsPanel');
    expect(servicesTab).not.toContain('ONNX MiniLM · ChromaDB');

    expect(pipelineTab).not.toContain('from-[#004e54]');
    expect(pipelineTab).toContain('E5 Đa ngữ INT8');

    expect(infraView).toContain('admin-infra-queue-pill-btn');
    expect(infraView).toContain('admin-infra-worker-pill-btn');

    expect(coreStrip).toContain('PostgreSQL');
    expect(coreStrip).toContain('Redis Cache');
    expect(coreStrip).toContain('Cloudflare R2');
    expect(coreStrip).toContain('Sao lưu DB');
  });
});
