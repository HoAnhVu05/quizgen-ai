import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  isSameQGroup,
  mergeServerAndLocalMessages,
  sanitizeGroupMetadataForStorage,
  sanitizeMessageForServer,
  upsertMessageInGroups,
} from '../../src/components/qgroup/qgroupHelpers';
import { resolveVoiceDisplayLabel } from '../../src/components/AudioMessagePlayer';
import {
  deduplicateDMsAndChannels,
  getGroupHideTokens,
  isGroupHidden,
  resolveChatDisplayInfo,
  scrubLeakedChannelMessages,
  scrubLeakedDMMessages,
} from '../../src/components/qgroup/chatUtils';
import { getAvatarGradient, getInitials, getSystemBrandLogoUrl, isSystemAdminIdentity } from '../../src/utils/avatarHelper';
import { getCleanChatName } from '../../src/components/forum/forumTypesAndData';
import { formatMessageTimestamp } from '../../src/components/copilot/CopilotMessageList';
import { resolveSafeBankExamTitle } from '../../src/components/copilot/copilotUIDriver';
import { sanitizeStaleWorkflowMessages } from '../../src/components/copilot/useCopilotChat';
import { quantaRecoveryBus } from '../../src/services/quantaRecoveryBus';
import type { QGroup, QGroupMessage } from '../../src/types';

describe('Q-Group optimistic merge & Quanta recovery guard', () => {
  afterEach(() => {
    vi.restoreAllMocks();
    quantaRecoveryBus.resetRecoveryAttempts();
  });

  it('preserves in-flight optimistic messages and localPreviewUrl during server sync merge', () => {
    const localBlobMsg: QGroupMessage = {
      id: 'msg-100',
      senderEmail: 'gv@uth.edu.vn',
      senderName: 'GV',
      text: 'Đang tải video',
      timestamp: '14:20',
      deliveryStatus: 'uploading',
      uploadProgress: 60,
      _clientSentAt: 1_000_000,
      attachment: {
        type: 'video',
        id: 'att-100',
        name: 'clip.mp4',
        fileUrl: 'blob:http://localhost/clip-100',
        localPreviewUrl: 'blob:http://localhost/clip-100',
      },
    };
    const uploadedDoneLocal: QGroupMessage = {
      id: 'msg-099',
      senderEmail: 'gv@uth.edu.vn',
      senderName: 'GV',
      text: '',
      timestamp: '14:19',
      deliveryStatus: 'sent',
      _clientSentAt: 999_000,
      attachment: {
        type: 'video',
        id: 'att-099',
        name: 'old.mp4',
        fileUrl: '/api/v1/documents/qgroups/attachments/abc_old.mp4',
        localPreviewUrl: 'blob:http://localhost/old-099',
      },
    };
    const serverEchoed: QGroupMessage = {
      id: 'msg-099',
      senderEmail: 'gv@uth.edu.vn',
      senderName: 'GV',
      text: '',
      timestamp: '14:19',
      attachment: {
        type: 'video',
        id: 'att-099',
        name: 'old.mp4',
        fileUrl: '/api/v1/documents/qgroups/attachments/abc_old.mp4',
      },
    };

    const merged = mergeServerAndLocalMessages(
      [serverEchoed],
      [uploadedDoneLocal, localBlobMsg],
      1_001_000
    );

    expect(merged.map((m) => m.id)).toEqual(['msg-099', 'msg-100']);
    expect(merged[0].deliveryStatus).toBe('sent');
    expect(merged[0].attachment?.localPreviewUrl).toBe('blob:http://localhost/old-099');
    expect(merged[1].deliveryStatus).toBe('uploading');
    expect(merged[1].uploadProgress).toBe(60);
  });

  it('strips transient client fields and blob URLs before sending message to server', () => {
    const dirty: QGroupMessage = {
      id: 'msg-200',
      senderEmail: 'gv@uth.edu.vn',
      senderName: 'GV',
      text: 'Hello',
      timestamp: '14:25',
      deliveryStatus: 'sending',
      uploadProgress: 100,
      uploadStage: 'Xong',
      _clientSentAt: 12345,
      attachment: {
        type: 'image',
        id: 'att-200',
        name: 'pic.webp',
        fileUrl: '/api/v1/documents/qgroups/attachments/abc_pic.webp',
        localPreviewUrl: 'blob:http://localhost/pic-200',
      },
    };

    const clean = sanitizeMessageForServer(dirty);
    expect((clean as any).deliveryStatus).toBeUndefined();
    expect((clean as any).uploadProgress).toBeUndefined();
    expect((clean as any)._clientSentAt).toBeUndefined();
    expect(clean.attachment?.localPreviewUrl).toBeUndefined();
    expect(clean.attachment?.fileUrl).toBe('/api/v1/documents/qgroups/attachments/abc_pic.webp');

    const baseGroup: QGroup = {
      id: 'qg-1',
      code: 'QG1',
      name: 'Nhóm 1',
      department: 'CNTT',
      description: '',
      ownerEmail: 'gv@uth.edu.vn',
      ownerName: 'GV',
      joinPolicy: 'open',
      memberCount: 1,
      members: ['gv@uth.edu.vn'],
      pendingRequests: [],
      messages: [dirty],
    };
    const updated = upsertMessageInGroups([baseGroup], 'qg-1', { ...dirty, deliveryStatus: 'sent' });
    expect(updated[0].messages).toHaveLength(1);
    expect(updated[0].messages[0].deliveryStatus).toBe('sent');
  });

  it('does NOT auto-wake Quanta copilot for manual errors when no active Quanta task is running', () => {
    const wakeEvents: any[] = [];
    const nudgeEvents: any[] = [];
    const onWake = (e: Event) => wakeEvents.push((e as CustomEvent).detail);
    const onNudge = (e: Event) => nudgeEvents.push((e as CustomEvent).detail);

    window.addEventListener('quanta:recovery-wake', onWake);
    window.addEventListener('quanta:proactive-help-nudge', onNudge);

    try {
      // Manual failure outside active Quanta task -> must NOT auto-open copilot or send recovery prompt
      quantaRecoveryBus.reportIncident({
        source: 'exam_generation',
        operationLabel: 'Sinh đề thủ công',
        errorMessage: 'Không tìm thấy nội dung văn bản',
        httpStatus: 400,
      });
      expect(wakeEvents).toHaveLength(0);
      expect(nudgeEvents).toHaveLength(1);

      // Active Quanta task failure -> SHOULD wake Quanta to recover
      const tid = quantaRecoveryBus.beginTask('Sinh 10 câu Chương 1');
      quantaRecoveryBus.reportIncident({
        source: 'exam_generation',
        operationLabel: 'Sinh đề tự động',
        errorMessage: 'Không tìm thấy nội dung văn bản',
        httpStatus: 400,
      });
      quantaRecoveryBus.endTask(tid);
      expect(wakeEvents).toHaveLength(1);
      expect(wakeEvents[0].autoOpenCopilot).toBe(true);
    } finally {
      window.removeEventListener('quanta:recovery-wake', onWake);
      window.removeEventListener('quanta:proactive-help-nudge', onNudge);
    }
  });

  it('tracks hidden groups and duplicate DMs consistently by id, code, and partner email', () => {
    const dm1: QGroup = {
      id: 'dm-100',
      code: 'DM-100',
      name: 'Hiệu',
      isDirect: true,
      ownerEmail: 'me@uth.edu.vn',
      directPartnerEmail: 'hieu@uth.edu.vn',
      members: ['me@uth.edu.vn', 'hieu@uth.edu.vn'],
      messages: [],
      createdAt: '2026-12-08',
    };
    const dmDuplicateSamePartner: QGroup = {
      ...dm1,
      id: 'dm-999',
      code: 'DM-999',
    };
    const hiddenSet = new Set(getGroupHideTokens(dm1, 'me@uth.edu.vn'));
    expect(isGroupHidden(dm1, 'me@uth.edu.vn', hiddenSet)).toBe(true);
    expect(isGroupHidden(dmDuplicateSamePartner, 'me@uth.edu.vn', hiddenSet)).toBe(true);
    expect(isGroupHidden({ ...dm1, id: 'grp-1', code: 'G1', isDirect: false }, 'me@uth.edu.vn', hiddenSet)).toBe(false);
  });

  it('resolves 1-1 DM partner name and email accurately for both creator and recipient in Forum share modal', () => {
    const dmFromPhien: QGroup = {
      id: 'dm-phien-han',
      code: 'DM-1',
      name: 'Bích Đặng Bảo Hân',
      isDirect: true,
      ownerEmail: 'phien.nguyen@uth.edu.vn',
      ownerName: 'Nguyễn Thị Phiên',
      directPartnerEmail: 'han.bich@uth.edu.vn',
      directPartnerName: 'Bích Đặng Bảo Hân',
      members: ['phien.nguyen@uth.edu.vn', 'han.bich@uth.edu.vn'],
      messages: [],
      createdAt: '2026-12-09',
    };

    // Người nhận (Bảo Hân) phải thấy tên + email của người đối thoại (Nguyễn Thị Phiên), không phải tên chính mình
    expect(getCleanChatName(dmFromPhien, 'Bích Đặng Bảo Hân', 'han.bich@uth.edu.vn')).toBe('Nguyễn Thị Phiên');
    const infoForHan = resolveChatDisplayInfo(dmFromPhien, 'han.bich@uth.edu.vn');
    expect(infoForHan.displayName).toBe('Nguyễn Thị Phiên');
    expect(infoForHan.partnerEmail).toBe('phien.nguyen@uth.edu.vn');

    // Người tạo (Nguyễn Thị Phiên) vẫn thấy tên + email đối tác là Bích Đặng Bảo Hân
    expect(getCleanChatName(dmFromPhien, 'Nguyễn Thị Phiên', 'phien.nguyen@uth.edu.vn')).toBe('Bích Đặng Bảo Hân');
    const infoForPhien = resolveChatDisplayInfo(dmFromPhien, 'phien.nguyen@uth.edu.vn');
    expect(infoForPhien.displayName).toBe('Bích Đặng Bảo Hân');
    expect(infoForPhien.partnerEmail).toBe('han.bich@uth.edu.vn');
  });

  it('ignores screen labels as examTitle in manage_question_bank and formats createdAt with date', () => {
    expect(resolveSafeBankExamTitle(undefined, 'Bước 4: Đóng gói & Xuất Đề thi')).toBeUndefined();
    expect(resolveSafeBankExamTitle(undefined, 'Ngân hàng đề thi')).toBeUndefined();
    expect(resolveSafeBankExamTitle(undefined, 'Đề thi Giải tích 1')).toBe('Đề thi Giải tích 1');
    expect(resolveSafeBankExamTitle('Đề gốc', 'Bước 4: Đóng gói & Xuất Đề thi')).toBe('Đề gốc');

    const formatted = formatMessageTimestamp({
      id: 'm1',
      role: 'assistant',
      content: 'ok',
      timestamp: '09:15',
      createdAt: '2026-12-08T02:15:00Z',
    });
    expect(formatted).toContain('08/12');
    expect(formatted).toContain('09:15');
    expect(
      formatMessageTimestamp({
        id: 'm2',
        role: 'assistant',
        content: 'welcome',
        timestamp: '',
      })
    ).toBe('');
  });

  it('strips stale running zombie workflow_live cards while keeping completed ones and assistant text', () => {
    const cleaned = sanitizeStaleWorkflowMessages([
      {
        id: 'bot-1',
        role: 'assistant',
        content: 'Em đã kiểm tra lại mục lục giáo trình tb-049.',
        timestamp: '16:15',
        actions: [
          {
            type: 'workflow_live',
            data: { workflowName: 'Bàn tay ảo: Chuỗi hành động đa bước', status: 'running', steps: [] },
          },
          { type: 'navigate', data: { screen: 'upload' } },
        ],
      },
      {
        id: 'workflow-1796829199',
        role: 'assistant',
        content: '',
        timestamp: '16:16',
        actions: [
          {
            type: 'workflow_live',
            data: { workflowName: 'Bàn tay ảo: Chuỗi hành động đa bước', status: 'running', steps: [] },
          },
        ],
      },
      {
        id: 'bot-2',
        role: 'assistant',
        content: 'Đã xuất đề xong.',
        timestamp: '16:17',
        actions: [
          {
            type: 'workflow_live',
            data: { workflowName: 'Bàn tay ảo: Xuất Word', status: 'completed', steps: [] },
          },
        ],
      },
    ]);

    expect(cleaned.map((m) => m.id)).toEqual(['bot-1', 'bot-2']);
    expect(cleaned[0].actions?.map((a) => a.type)).toEqual(['navigate']);
    expect(cleaned[1].actions?.[0].data?.status).toBe('completed');
  });

  it('keeps qg-* academic channels out of DM deduplication and resolves QuizGen Admin initial as Q', () => {
    const groups: QGroup[] = [
      {
        id: 'qg-1794974234661',
        code: 'QGRP-01',
        name: 'Kênh Bộ môn AI',
        ownerEmail: 'avanimechannel@gmail.com',
        ownerName: 'Hồ Anh Vũ',
        joinPolicy: 'open',
        members: ['avanimechannel@gmail.com', 'nguyencuongpy2005@gmail.com'],
        memberCount: 2,
        messages: [],
        isDirect: true,
        directPartnerEmail: 'nguyencuongpy2005@gmail.com',
        isStudyChannel: true,
      },
      {
        id: 'dm-avanime-cuong',
        code: 'DM-1',
        name: 'Nguyễn Cường',
        ownerEmail: 'avanimechannel@gmail.com',
        ownerName: 'Hồ Anh Vũ',
        joinPolicy: 'open',
        members: ['avanimechannel@gmail.com', 'nguyencuongpy2005@gmail.com'],
        memberCount: 2,
        messages: [],
        isDirect: true,
        directPartnerEmail: 'nguyencuongpy2005@gmail.com',
      },
    ];

    const deduped = deduplicateDMsAndChannels(groups);
    expect(deduped).toHaveLength(2);
    const channel = deduped.find((g) => g.id === 'qg-1794974234661');
    expect(channel?.isDirect).toBe(false);
    expect(channel?.directPartnerEmail).toBeUndefined();
    expect(channel?.isStudyChannel).toBeUndefined();

    expect(getInitials('Ban Quản trị QuizGen AI', 'quizgen.ai.team@gmail.com')).toBe('Q');
    expect(getInitials('ThS. Ban Quản trị QuizGen AI')).toBe('Q');
    expect(isSystemAdminIdentity('quizgen.ai.team@gmail.com', 'Admin Ban Quản trị QuizGen AI')).toBe(true);
    expect(getAvatarGradient('quizgen.ai.team@gmail.com')).toBe('from-[#008689] to-[#00a896]');
    expect(getSystemBrandLogoUrl()).toBe('/logo.png');
  });

  it('prevents empty code collision between DM and group rooms and hides raw voice filenames', () => {
    const groupNoCode: QGroup = {
      id: 'qg-room-1',
      code: '',
      name: 'Nhóm chuyên môn',
      ownerEmail: 'gv@uth.edu.vn',
      ownerName: 'GV',
      joinPolicy: 'open',
      members: ['gv@uth.edu.vn'],
      memberCount: 1,
      messages: [],
      isDirect: false,
    };
    const dmNoCode: QGroup = {
      id: 'dm-room-1',
      code: '',
      name: 'Liêu Thanh Hậu',
      ownerEmail: 'gv@uth.edu.vn',
      ownerName: 'GV',
      directPartnerEmail: 'hau@uth.edu.vn',
      joinPolicy: 'open',
      members: ['gv@uth.edu.vn', 'hau@uth.edu.vn'],
      memberCount: 2,
      messages: [],
      isDirect: true,
    };
    const dmSameCodeAsGroup: QGroup = { ...dmNoCode, id: 'dm-room-2', code: 'SHARED' };
    const groupSameCode: QGroup = { ...groupNoCode, id: 'qg-room-2', code: 'SHARED' };

    expect(isSameQGroup(groupNoCode, dmNoCode)).toBe(false);
    expect(isSameQGroup(dmSameCodeAsGroup, groupSameCode)).toBe(false);
    expect(isSameQGroup(groupNoCode, '')).toBe(false);

    const updated = upsertMessageInGroups([groupNoCode, dmNoCode], 'qg-room-1', {
      id: 'msg-v1',
      senderEmail: 'gv@uth.edu.vn',
      senderName: 'GV',
      text: 'Tin nhóm',
      timestamp: '00:29',
    });
    expect(updated[0].messages).toHaveLength(1);
    expect(updated[1].messages).toHaveLength(0);

    expect(resolveVoiceDisplayLabel('voice_1797269378005.webm')).toBe('Tin nhắn thoại');
    expect(resolveVoiceDisplayLabel('Ghi âm (00:03)')).toBe('Ghi âm (00:03)');
    expect(resolveVoiceDisplayLabel('Bai_nghe_Unit_1.mp3')).toBe('Bai_nghe_Unit_1.mp3');
  });

  it('scrubs leaked friend welcome & foreign channel announcements from channels', () => {
    const cleanedNhom2 = scrubLeakedChannelMessages('Nhóm 2', [
      { id: 'm1', isSystem: true, text: '🎉 Hiệu Huỳnh Hồ Hiệu đã thêm HIỆU HUỲNH (nhiu@gmail.com) vào kênh #Bảng nhóm.' },
      { id: 'm2', isSystem: true, text: 'Anh Vũ và HIỆU HUỲNH đã trở thành bạn bè! Hãy gửi lời chào.' },
      { id: 'm3', isSystem: true, text: '🎉 Anh Vũ đã thêm đồng nghiệp vào kênh #Nhóm 2.' },
      { id: 'm4', isSystem: false, text: 'Tin nhắn bình thường' },
    ]);
    expect(cleanedNhom2.map((m) => m.id)).toEqual(['m3', 'm4']);

    const cleanedBangNhom = deduplicateDMsAndChannels([
      {
        id: 'qg-bn',
        code: 'QGRP-BN',
        name: 'Bảng nhóm',
        ownerEmail: 'a@uth.edu.vn',
        ownerName: 'A',
        joinPolicy: 'open',
        memberCount: 2,
        members: ['a@uth.edu.vn', 'b@uth.edu.vn'],
        messages: [
          { id: 'mb1', isSystem: true, senderEmail: 'system', senderName: 'Sys', timestamp: '08:44', text: '🎉 Nguyen Thi Phien đã thêm idol du vào kênh #Bảng nhóm.' },
        ],
      },
    ]);
    expect(cleanedBangNhom[0].messages).toHaveLength(1);
  });

  it('scrubs leaked 3rd-party messages from DMs and deduplicates cross-room leaked IDs', () => {
    const dmCleaned = scrubLeakedDMMessages(['a@uth.edu.vn', 'b@uth.edu.vn'], [
      { id: 'd1', senderEmail: 'a@uth.edu.vn', text: 'Tin 1-1' },
      { id: 'd2', senderEmail: 'c@uth.edu.vn', text: 'Tin nhóm lọt vào 1-1' },
      { id: 'd3', isSystem: true, senderEmail: 'system', text: '🎉 A đã thêm C vào kênh #Báo đời.' },
      { id: 'd4', isSystem: true, senderEmail: 'system', text: '🎉 A và B đã trở thành bạn bè!' },
    ]);
    expect(dmCleaned.map((m) => m.id)).toEqual(['d1', 'd4']);

    const rooms = deduplicateDMsAndChannels([
      {
        id: 'qg-1',
        code: 'QGRP-1',
        name: 'Nhóm 1',
        ownerEmail: 'a@uth.edu.vn',
        ownerName: 'A',
        joinPolicy: 'open',
        memberCount: 2,
        members: ['a@uth.edu.vn', 'c@uth.edu.vn'],
        messages: [
          { id: 'shared-1', senderEmail: 'c@uth.edu.vn', senderName: 'C', timestamp: '10:00', text: 'Chỉ ở Nhóm 1' },
        ],
      },
      {
        id: 'qg-2',
        code: 'QGRP-2',
        name: 'Nhóm 2',
        ownerEmail: 'b@uth.edu.vn',
        ownerName: 'B',
        joinPolicy: 'open',
        memberCount: 2,
        members: ['b@uth.edu.vn', 'd@uth.edu.vn'],
        messages: [
          { id: 'shared-1', senderEmail: 'c@uth.edu.vn', senderName: 'C', timestamp: '10:00', text: 'Chỉ ở Nhóm 1' },
          { id: 'ok-2', senderEmail: 'd@uth.edu.vn', senderName: 'D', timestamp: '10:05', text: 'Tin Nhóm 2' },
        ],
      },
    ]);
    expect(rooms[0].messages.map((m) => m.id)).toEqual(['shared-1']);
    expect(rooms[1].messages.map((m) => m.id)).toEqual(['ok-2']);
  });

  it('enforces exact id matching, roomId pending isolation, and metadata-only localStorage sanitization', () => {
    const groupA: QGroup = {
      id: 'qg-room-a',
      code: 'SHARED-CODE',
      name: 'Phòng A',
      department: 'CNTT',
      description: '',
      ownerEmail: 'a@uth.edu.vn',
      ownerName: 'A',
      joinPolicy: 'open',
      memberCount: 1,
      members: ['a@uth.edu.vn'],
      pendingRequests: [],
      messages: [
        {
          id: 'pending-a',
          groupId: 'qg-room-a',
          roomId: 'qg-room-a',
          senderEmail: 'a@uth.edu.vn',
          senderName: 'A',
          text: 'Đang gửi ở phòng A',
          timestamp: '10:00',
          deliveryStatus: 'sending',
          _clientSentAt: 1_000_000,
        },
      ],
    };

    // Không bao giờ match chuỗi string qua code để tránh đụng nhầm phòng khi cùng code hoặc code rỗng
    expect(isSameQGroup(groupA, 'SHARED-CODE')).toBe(false);
    expect(isSameQGroup(groupA, 'qg-room-a')).toBe(true);

    // Tin optimistic gắn roomId='qg-room-a' tuyệt đối không được trộn vào phòng B
    const mergedForB = mergeServerAndLocalMessages([], groupA.messages, 1_001_000, 'qg-room-b');
    expect(mergedForB).toHaveLength(0);

    const mergedForA = mergeServerAndLocalMessages([], groupA.messages, 1_001_000, 'qg-room-a');
    expect(mergedForA.map((m) => m.id)).toEqual(['pending-a']);

    // Metadata lưu localStorage không mang theo mảng messages[] khổng lồ
    const metaOnly = sanitizeGroupMetadataForStorage(groupA);
    expect(metaOnly.id).toBe('qg-room-a');
    expect(metaOnly.messages).toEqual([]);
  });
});
