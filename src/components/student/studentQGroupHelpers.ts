import type { FriendRequest, QGroup, QGroupAttachment, QGroupMessage } from '../../types';
import type { ResolvedChatInfo } from '../qgroup/chatUtils';
import { initials } from '../qgroup/qgroupHelpers';

export interface StudentStudyGroupRaw {
  id: string;
  name: string;
  subject?: string;
  semester?: string;
  description?: string;
  lecturerName?: string;
  lecturerEmail?: string;
  joinCode?: string;
  joinPolicy?: string;
  memberCount?: number;
  myStatus?: string;
  myMemberRole?: string;
  createdAt?: string;
  updatedAt?: string;
}

export interface StudentSocialContactRaw {
  id: string;
  contactId: string;
  pairKey: string;
  partnerEmail: string;
  partnerName: string;
  partnerTitle?: string;
  partnerAvatarUrl?: string;
  isUnfriended?: boolean;
  lastMessage?: string;
  lastTimestamp?: string;
  lastCreatedAt?: string;
  unreadCount?: number;
}

export function mapStudyGroupToQGroup(
  sg: StudentStudyGroupRaw,
  messages: QGroupMessage[] = [],
  memberEmails: string[] = []
): QGroup {
  const updatedMs = sg.updatedAt ? new Date(sg.updatedAt).getTime() : Date.now();
  return {
    id: sg.id,
    code: sg.joinCode || sg.id,
    name: sg.name,
    department: sg.subject || 'Kênh học tập',
    description: sg.description || `Lớp học phần ${sg.subject || ''} · GV: ${sg.lecturerName || 'Giảng viên'}`.trim(),
    ownerEmail: (sg.lecturerEmail || '').trim().toLowerCase(),
    ownerName: sg.lecturerName || 'Giảng viên',
    joinPolicy: sg.joinPolicy === 'approval' ? 'approval_required' : sg.joinPolicy === 'closed' ? 'invite_only' : 'open',
    memberCount: Number(sg.memberCount ?? memberEmails.length ?? 0),
    members: memberEmails,
    pendingRequests: [],
    messages,
    isDirect: false,
    type: 'channel',
    unreadCount: 0,
    updatedAt: Number.isFinite(updatedMs) ? updatedMs : Date.now(),
  };
}

export function mapDirectContactToQGroup(
  c: StudentSocialContactRaw,
  myEmail: string,
  messages: QGroupMessage[] = []
): QGroup {
  const cleanPartner = (c.partnerEmail || '').trim().toLowerCase();
  const updatedMs = c.lastCreatedAt ? new Date(c.lastCreatedAt).getTime() : Date.now();
  const placeholderMsg: QGroupMessage[] =
    messages.length > 0
      ? messages
      : c.lastMessage
      ? [
          {
            id: `preview-${c.id}`,
            senderEmail: cleanPartner,
            senderName: c.partnerName || cleanPartner.split('@')[0],
            text: c.lastMessage,
            timestamp: c.lastTimestamp || '',
          },
        ]
      : [];

  return {
    id: `sdm::${cleanPartner}`,
    code: `DM-${cleanPartner}`,
    name: c.partnerName || cleanPartner.split('@')[0],
    department: c.partnerTitle || 'Sinh viên',
    description: 'Trò chuyện trực tiếp 1-1',
    ownerEmail: myEmail,
    ownerName: myEmail.split('@')[0],
    joinPolicy: 'invite_only',
    memberCount: 2,
    members: [myEmail, cleanPartner],
    pendingRequests: [],
    messages: placeholderMsg,
    isDirect: true,
    type: 'direct',
    directPartnerEmail: cleanPartner,
    directPartnerName: c.partnerName || cleanPartner.split('@')[0],
    directPartnerAvatarUrl: c.partnerAvatarUrl || '',
    isUnfriended: Boolean(c.isUnfriended),
    unreadCount: Number(c.unreadCount || 0),
    updatedAt: Number.isFinite(updatedMs) ? updatedMs : Date.now(),
  };
}

export function mapRawStudyOrDmMessage(
  raw: any,
  groupId: string,
  assignmentsById: Map<string, any>
): QGroupMessage {
  const att = raw?.attachment || null;
  let studyAssignment: QGroupMessage['studyAssignment'] | undefined;
  let normalAtt: QGroupAttachment | undefined;

  if (att && att.type === 'study_assignment' && att.id) {
    const liveAsg = assignmentsById.get(att.id);
    studyAssignment = {
      assignmentId: String(att.id),
      groupId,
      title: String(liveAsg?.title || att.name || 'Bài kiểm tra / Ôn tập'),
      mode: (liveAsg?.mode || att.mode) === 'mock_exam' ? 'mock_exam' : 'practice',
      questionCount: Number(liveAsg?.questionCount ?? att.questionCount ?? 0),
      durationMinutes: Number(liveAsg?.durationMinutes ?? att.durationMinutes ?? 30),
      openAt: liveAsg?.openAt ?? att.openAt ?? null,
      closeAt: liveAsg?.closeAt ?? att.closeAt ?? null,
    };
  } else if (att && att.name) {
    normalAtt = {
      type: att.type || 'file',
      id: String(att.id || raw.id || ''),
      name: String(att.name),
      size: att.size ? String(att.size) : undefined,
      fileUrl: att.fileUrl ? String(att.fileUrl) : undefined,
      fileType: att.fileType ? String(att.fileType) : undefined,
      duration: typeof att.duration === 'number' ? att.duration : undefined,
      waveform: Array.isArray(att.waveform) ? att.waveform : undefined,
    };
  }

  return {
    id: String(raw.id),
    senderEmail: String(raw.senderEmail || '').trim().toLowerCase(),
    senderName: String(raw.senderName || raw.senderEmail || 'Thành viên'),
    senderTitle: String(raw.senderTitle || ''),
    senderAvatarUrl: String(raw.senderAvatarUrl || ''),
    text: String(raw.text || ''),
    timestamp: String(raw.timestamp || ''),
    isPinned: Boolean(raw.isPinned),
    isEdited: Boolean(raw.isEdited),
    reactions: raw.reactions && typeof raw.reactions === 'object' ? raw.reactions : undefined,
    replyTo: raw.replyTo && typeof raw.replyTo === 'object' ? raw.replyTo : undefined,
    attachment: normalAtt,
    studyAssignment,
  };
}

export function buildStudentActiveChatInfo(
  group: QGroup,
  studyGroupMeta?: StudentStudyGroupRaw | null,
  dmTitle?: string
): ResolvedChatInfo {
  if (group.isDirect) {
    const name = group.directPartnerName || group.name;
    return {
      displayName: name,
      avatarInitials: initials(name),
      partnerEmail: group.directPartnerEmail,
      avatarUrl: group.directPartnerAvatarUrl,
      displayRoleOrMembers: dmTitle || group.department || 'Kết nối trực tiếp',
      isDirect: true,
    };
  }
  const lecturerLabel = studyGroupMeta?.lecturerName ? `GV: ${studyGroupMeta.lecturerName}` : group.department;
  return {
    displayName: group.name,
    avatarInitials: initials(group.name),
    displayRoleOrMembers: `${group.memberCount || 0} thành viên · ${lecturerLabel}`,
    isDirect: false,
  };
}

export function mapStudentFriendRequests(
  incoming: any[],
  sent: any[],
  myEmail: string
): { incomingList: FriendRequest[]; sentList: FriendRequest[] } {
  const incomingList: FriendRequest[] = (incoming || []).map((r) => ({
    id: String(r.id),
    senderEmail: String(r.senderEmail || '').toLowerCase(),
    senderName: String(r.senderName || r.senderEmail || ''),
    senderTitle: String(r.senderTitle || 'Sinh viên'),
    senderAvatarUrl: String(r.senderAvatarUrl || ''),
    targetEmail: myEmail,
    requestedAt: String(r.timestamp || ''),
    status: 'pending',
  }));
  const sentList: FriendRequest[] = (sent || []).map((r) => ({
    id: String(r.id),
    senderEmail: myEmail,
    senderName: myEmail.split('@')[0],
    targetEmail: String(r.receiverEmail || '').toLowerCase(),
    recipientEmail: String(r.receiverEmail || '').toLowerCase(),
    senderTitle: String(r.receiverTitle || 'Sinh viên'),
    senderAvatarUrl: String(r.receiverAvatarUrl || ''),
    requestedAt: String(r.timestamp || ''),
    status: 'pending',
  }));
  return { incomingList, sentList };
}
