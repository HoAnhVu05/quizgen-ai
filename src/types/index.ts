export type ScreenId = 'dashboard' | 'upload' | 'generate' | 'review' | 'bank' | 'admin_portal' | 'forum' | 'qgroup' | 'support' | 'study_groups';
export type AuthScreenId = 'login' | 'register';

export type UserRole = 'student' | 'lecturer' | 'head_of_department' | 'admin';

export interface SecurityAuditLog {
  id: string;
  timestamp: string;
  actorEmail: string;
  action: string;
  detail: string;
  severity: 'info' | 'warning' | 'critical';
  ipAddress: string;
}

export interface UserProfile {
  id: string;
  fullName: string;
  email: string;
  academicTitle?: string;
  department?: string;
  faculty?: string;
  university?: string;
  role: UserRole;
  roleLabel?: string;
  avatarUrl?: string;
  office?: string;
  subjects?: string;
  researchFocus?: string;
  phone?: string;
  authProvider?: 'local' | 'google';
  status?: 'active' | 'locked' | 'deleted' | 'pending_approval' | 'pending_role_selection' | 'rejected';
  verificationStatus?: 'approved' | 'pending' | 'rejected';
  rejectReason?: string;
  lockType?: 'temporary' | 'permanent';
  lockReason?: string;
  lockedUntil?: string;
  lockedAt?: string;
  deletedAt?: string;
  deletedBy?: string;
  deleteReason?: string;
  twoFactorVerified?: boolean;
  planTier?: 'FREE' | 'PRO_MONTH' | 'PRO_YEAR' | 'ENTERPRISE' | string;
  planExpiresAt?: string;
  isActive?: boolean;
  createdAt?: string;
  staffId?: string;
  academicPosition?: string;
  phoneNumber?: string;
  officeRoom?: string;
  primarySubjects?: string;
  researchInterests?: string;
  defaultExamDuration?: number;
  bio?: string;
}

export interface SubscriptionPlan {
  id: string;
  name: string;
  code: string;
  price_vnd: number;
  duration_days: number;
  max_documents: number;
  max_questions_month: number;
  max_exams_month: number;
  token_limit?: number;
  allow_qti_export: boolean;
  allow_full_bloom: boolean;
  features: string[];
  is_popular?: boolean;
}

export interface UserSubscriptionInfo {
  user_id: string;
  plan_code: string;
  effective_plan_code?: string;
  effective_token_limit?: number;
  plan_name: string;
  status: string;
  is_free: boolean;
  starts_at?: string;
  expires_at?: string;
  token_quota?: {
    effectiveUsed: number;
    effectiveLimit: number;
    remainingTokens: number;
    usagePercent: number;
    isOverQuota?: boolean;
  };
  quotas: {
    max_documents: number;
    documents_used: number;
    max_questions_month: number;
    questions_used_month: number;
    max_exams_month: number;
    exams_used_month: number;
    max_upload_mb?: number;
    upload_burst_2m?: number;
    upload_hourly?: number;
    allow_qti_export: boolean;
    allow_full_bloom: boolean;
  };
}

export interface OrderData {
  order_id: string;
  order_code: string;
  plan_id: string;
  plan_name: string;
  plan_code: string;
  amount_vnd: number;
  original_amount_vnd?: number;
  discount_percent?: number;
  voucher_code?: string | null;
  status?: string;
  instant_activated?: boolean;
  transfer_content: string;
  bank_info: {
    bank_name: string;
    account_no: string;
    account_name: string;
  };
  qr_url: string;
  countdown_seconds: number;
  expires_at: string;
}

export type BloomLevel = 'Nhận biết' | 'Thông hiểu' | 'Vận dụng' | 'Phân tích';
export type QuestionStatus =
  | 'pending'
  | 'submitted_to_hod'
  | 'approved'
  | 'rejected'
  | 'locked_for_exam';

export interface SourceChunk {
  id: string;
  pageNumber: number;
  chapter: string;
  textSnippet: string;
  relevanceScore: number;
}

export interface QuestionOption {
  id: string;
  label: string; // A, B, C, D
  text: string;
}

export interface Question {
  id: string;
  documentId?: string;
  sourceChunkId: string;
  sourceEvidence?: string;
  pageNumber?: number | string;
  textbookName: string;
  chapter: string;
  bloomLevel: BloomLevel;
  question: string;
  options: QuestionOption[];
  correctAnswerId: string;
  explanation: string;
  confidenceScore: number;
  status: QuestionStatus;
  createdAt: string;
  hodFeedback?: string;
  examCodes?: string[];
  hasFormula?: boolean;
  hasImage?: boolean;
  imageUrl?: string;
  imageCaption?: string;
  imageWidthPct?: number;
  imagePositionPct?: number;
  imageAlign?: 'left' | 'center' | 'right';
  imageOffsetPct?: number;
  answerLines?: number;
  answerLineSpacing?: 'compact' | 'normal' | 'wide';
  answerLineWidthPct?: number;
  // Mở rộng hỗ trợ Đề thi đa phần & Đa dạng loại câu hỏi chuẩn Quốc gia/Quốc tế
  questionType?:
    | 'SINGLE_CHOICE'
    | 'GROUP_PASSAGE'
    | 'TRUE_FALSE_GROUP'
    | 'MULTIPLE_RESPONSE'
    | 'SHORT_ANSWER'
    | 'MATCHING'
    | 'ESSAY';
  answerMode?: 'MCQ_OMR' | 'OMR_2025' | 'WRITTEN';
  examStandard?: 'UNIVERSITY_ABCD' | 'THPT_2025' | 'GENERAL_PAPER';
  sectionId?: string;
  sectionTitle?: string;
  sectionOrder?: number;
  points?: number;
  passageData?: {
    id: string;
    title: string;
    content: string;
    isCloze?: boolean;
    hasImage?: boolean;
    imageUrl?: string;
    imageCaption?: string;
  };
  statements?: {
    id: string;
    label: string; // a, b, c, d
    text: string;
    isCorrect: boolean;
    explanation?: string;
  }[];
  correctAnswerIds?: string[]; // Cho MULTIPLE_RESPONSE
  shortAnswer?: string | number; // Cho SHORT_ANSWER
  matchingPairs?: {
    id: string;
    leftText: string;
    rightText: string;
  }[]; // Cho MATCHING
  sampleAnswer?: string; // Cho ESSAY (Bài giải / Đáp án mẫu chi tiết)
  essayRubric?: {
    id?: string;
    step: string;
    score: number;
  }[]; // Cho ESSAY (Thang điểm từng bước)
  // Bảo toàn dữ liệu gốc khi giảng viên chuyển đổi qua lại giữa các dạng câu hỏi (Non-destructive Conversion)
  _preservedOptions?: QuestionOption[];
  _preservedCorrectAnswerId?: string;
  _preservedCorrectAnswerIds?: string[];
  _preservedStatements?: {
    id: string;
    label: string;
    text: string;
    isCorrect: boolean;
    explanation?: string;
  }[];
  _preservedMatchingPairs?: {
    id: string;
    leftText: string;
    rightText: string;
  }[];
  _preservedShortAnswer?: string | number;
  _preservedSampleAnswer?: string;
  _preservedEssayRubric?: {
    id?: string;
    step: string;
    score: number;
  }[];
  isFallback?: boolean;
  needsReview?: boolean;
  criticStatus?: 'pass' | 'warning' | 'fallback_warning' | string;
  criticNote?: string;
}

export * from './examBlueprint';
export * from './examPaperConfig';

export interface OcrPreflightMeta {
  kind?: string;
  totalPages?: number;
  textOkPages?: number;
  imageScanPages?: number;
  brokenCmapPages?: number;
  ocrNeededPages?: number;
  maxOcrLimit?: number;
  queueAhead?: number;
  estimatedMinutesMin?: number;
  estimatedMinutesMax?: number;
  estimatedLabelVi?: string;
  completedOcrPages?: number;
  ocrPercent?: number;
  ocrWarning?: boolean;
  unsupportedMathTypeCount?: number;
  parseWarnings?: string[];
  verifiedMeta?: Record<string, any>;
  detectedLanguage?: string;
}

export interface SimilarMatchMeta {
  matchedDocId: string;
  matchedDocName: string;
  matchedLineageId: string;
  matchedVersionNumber: number;
  nextVersionNumber: number;
  similarityPct: number;
  containmentPct: number;
  jaccardPct: number;
  simhashPct: number;
  matchedPageCount: number;
  newPageCount: number;
  isSameOwner: boolean;
  matchedIsShared?: boolean;
}

export interface PendingVersionInfo {
  id: string;
  name: string;
  versionNumber: number;
  status: string;
  progress: number;
  stage?: string;
  statusDetail?: string;
  errorMessage?: string | null;
  similarMeta?: SimilarMatchMeta | null;
  ocrMeta?: OcrPreflightMeta | null;
  uploadedAt?: string;
}

export interface TextbookFile {
  id: string;
  name: string;
  size: string;
  totalPages: number;
  chaptersCount: number;
  status: 'screening' | 'awaiting_ocr_confirm' | 'awaiting_lineage_confirm' | 'uploading' | 'extracting' | 'embedding' | 'ready' | 'error' | 'cancelled' | 'quarantined' | 'appealing' | 'rejected_final';
  progress: number;
  errorMessage?: string;
  ocrMeta?: OcrPreflightMeta;
  similarMeta?: SimilarMatchMeta | null;
  versionCount?: number;
  readyVersionCount?: number;
  sharedVersionCount?: number;
  latestVersionNumber?: number;
  pendingVersion?: PendingVersionInfo | null;
  pendingVersions?: PendingVersionInfo[];
  scanLanguage?: string;
  moderationStatus?: string;
  moderationCategory?: string;
  moderationReason?: string;
  appealStatus?: string;
  appealReason?: string;
  adminReviewNote?: string;
  uploadedAt: string;
  chunksPreview?: string[];
  userId?: string;
  isOwner?: boolean;
  authorName?: string;
  subject?: string;
  major?: string;
  faculty?: string;
  university?: string;
  academicLevel?: string;
  isShared?: boolean;
  sharingScope?: 'private' | 'department' | 'public';
  isApproved?: boolean;
  approvedBy?: string;
  approvedAt?: string;
  usageCount?: number;
  lineageId?: string;
  versionNumber?: number;
  isActiveVersion?: boolean;
  versionNote?: string;
  workerStatus?: 'none' | 'queued' | 'processing' | 'completed' | 'failed' | 'revoked' | 'cancelled' | string;
  workerProgress?: number;
  workerStage?: string;
  workerCompletedAt?: string;
}

export interface ToastMessage {
  id: string;
  type: 'success' | 'info' | 'warning' | 'error';
  title: string;
  message: string;
  onClick?: () => void;
}

export interface ExamExportConfig {
  universityName: string;
  facultyName: string;
  subjectName: string;
  examTitle: string;
  durationMinutes: number;
  examCodeCount: number; // e.g. 4 mã đề (101, 102, 103, 104)
  shuffleQuestions: boolean;
  shuffleOptions: boolean;
  includeAnswerKey: boolean;
  includeExplanation: boolean;
  includeOmrSheet?: boolean;
  baseExamCode?: number;
  format: 'docx' | 'pdf' | 'qti' | 'zip';
}

export interface QGroupAttachment {
  type: 'textbook' | 'exam' | 'file' | 'image' | 'video' | 'audio';
  id: string;
  name: string;
  subject?: string;
  size?: string;
  fileUrl?: string;
  fileType?: string;
  totalPages?: number;
  questionCount?: number;
  durationMinutes?: number;
  duration?: number;
  waveform?: number[];
  authorName?: string;
  localPreviewUrl?: string;
  versionNumber?: number;
  lineageId?: string;
  versionNote?: string;
}

export type QGroupMessageDeliveryStatus =
  | 'preparing'
  | 'uploading'
  | 'sending'
  | 'sent'
  | 'failed';

export interface QGroupMessage {
  id: string;
  groupId?: string;
  roomId?: string;
  senderEmail: string;
  senderName: string;
  senderTitle?: string;
  senderAvatarUrl?: string;
  avatarColor?: string;
  text?: string;
  timestamp: string;
  createdAt?: string | number;
  isSystem?: boolean;
  isPinned?: boolean;
  isEdited?: boolean;
  isRecalled?: boolean;
  deliveryStatus?: QGroupMessageDeliveryStatus;
  uploadProgress?: number;
  uploadStage?: string;
  deliveryError?: string;
  _clientSentAt?: number;
  replyTo?: {
    id: string;
    senderName: string;
    text: string;
  };
  readBy?: string[];
  reactions?: Record<string, string[]>;
  attachment?: QGroupAttachment;
  attachments?: QGroupAttachment[];
  studyAssignment?: {
    assignmentId: string;
    groupId: string;
    title: string;
    mode: 'practice' | 'mock_exam';
    questionCount: number;
    durationMinutes: number;
    openAt?: string | null;
    closeAt?: string | null;
  };
  sharedPost?: {
    id: string;
    tag: string;
    title?: string;
    authorName: string;
    authorTitle?: string;
    department?: string;
    content: string;
    fullContent?: string;
    attachmentFileName?: string;
    attachmentFileSize?: string;
    attachmentUrl?: string;
    imageUrl?: string;
    videoUrl?: string;
    timestamp?: string;
    note?: string;
  };
}

export interface QGroupPendingRequest {
  id: string;
  email: string;
  name: string;
  title?: string;
  requestedAt: string;
}

export interface QGroup {
  id: string;
  code: string;
  name: string;
  department: string;
  description: string;
  ownerEmail: string;
  ownerName: string;
  joinPolicy: 'open' | 'approval_required' | 'invite_only';
  memberCount: number;
  members: string[]; // emails
  pendingRequests: QGroupPendingRequest[];
  messages: QGroupMessage[];
  pinnedMessageId?: string;
  isPinned?: boolean;
  pinnedBy?: string[];
  type?: 'direct' | 'channel' | string;
  isDirect?: boolean;
  isUnfriended?: boolean;
  directPartnerEmail?: string;
  directPartnerName?: string;
  directPartnerAvatarUrl?: string;
  ownerAvatarUrl?: string;
  unreadCount?: number;
  muted?: boolean;
  updatedAt?: number;
}

export interface QGroupInvitation {
  id: string;
  groupId: string;
  groupName: string;
  groupCode: string;
  department?: string;
  inviterName: string;
  inviterEmail: string;
  targetEmail: string;
  targetName?: string;
  invitedAt: string;
  status: 'pending' | 'accepted' | 'declined' | 'rejected';
}

export interface FriendRequest {
  id: string;
  senderEmail: string;
  senderName: string;
  senderTitle?: string;
  senderAvatarUrl?: string;
  senderAvatarColor?: string;
  targetEmail: string;
  recipientEmail?: string;
  requestedAt: string;
  status: 'pending' | 'accepted' | 'declined';
}

export interface PublicUserProfile {
  id: string;
  email: string;
  fullName: string;
  academicTitle?: string;
  role: UserRole;
  university?: string;
  faculty?: string;
  department?: string;
  office?: string;
  subjects?: string;
  researchFocus?: string;
  bio?: string;
  avatarUrl?: string;
  avatarColor?: string;
  isFriend?: boolean;
  hasPendingRequest?: boolean;
  sharedTextbooks: Array<{
    id: string;
    name: string;
    totalPages: number;
    chaptersCount: number;
    subject?: string;
  }>;
  forumPosts: Array<{
    id: string;
    title: string;
    content: string;
    createdAt: string;
    likesCount: number;
    commentsCount: number;
  }>;
}
