import apiClient, { API_BASE } from '../apiClient';
import type { CommandHandler } from '../quantaCommandRegistry';
import {
  dispatchWindowEvent,
  getCurrentUserFromStorage,
  navigateToScreen,
  playCommandWithReplay,
  spotlightIfVisible,
} from './helpers';

type RegisterFn = (id: string, handler: CommandHandler) => () => void;

function emitStudyGroupsSync(detail: Record<string, any>): void {
  dispatchWindowEvent('quanta:study-groups-sync', detail);
}

/**
 * Đăng ký nhóm lệnh Lớp học tập HS/SV (`studyGroup.list`, `studyGroup.manage`).
 */
export function registerStudyGroupCommands(register: RegisterFn): void {
  register('studyGroup.list', async (params: any = {}) => {
    const user = getCurrentUserFromStorage();
    const alreadyExecuted = Boolean(params?.alreadyExecutedByBackend);
    const skipVisual = Boolean(params?.skipVisual);
    const skipNavigate = Boolean(params?.skipNavigate);
    const silentSync = Boolean(params?.silentSync);
    const delta = params?.deltaPayload;
    const targetScreen = 'qgroup';

    if (!skipNavigate) {
      await navigateToScreen(targetScreen);
    }

    let groups: any[] = Array.isArray(delta?.groups)
      ? delta.groups
      : Array.isArray(params?.groups)
      ? params.groups
      : [];
    let httpStatus = 200;

    if (!alreadyExecuted) {
      const email = String(params?.lecturerEmail || params?.studentEmail || user.email || '').trim();
      if (!email) {
        return { ok: false, status: 'unauthorized', error: 'Không xác định được email người dùng để tải lớp học tập.' };
      }
      const isStudent = String(params?.role || '').toUpperCase() === 'STUDENT';
      const endpoint = isStudent
        ? `${API_BASE}/student/groups/my?student_email=${encodeURIComponent(email)}`
        : `${API_BASE}/student/groups/lecturer?lecturer_email=${encodeURIComponent(email)}&archived=${Boolean(params?.archived)}`;
      const res = await apiClient.fetch(endpoint, { headers: { 'X-Quanta-Silent': '1' } });
      httpStatus = res.status;
      const data = await res.json().catch(() => null);
      if (!res.ok) {
        return {
          ok: false,
          status: 'failed',
          data: { httpStatus, response: data },
          error: data?.detail || `Không thể tải danh sách lớp học tập (${httpStatus}).`,
        };
      }
      groups = Array.isArray(data?.groups) ? data.groups : [];
    }

    if (!silentSync) {
      emitStudyGroupsSync({ action: 'list', groups });
    }
    if (!skipVisual && !params?.visualSteps) {
      await spotlightIfVisible('qgroup-sidebar-create-study-btn', 'Danh sách Kênh học tập', 800, { skipVisual });
    }

    return {
      ok: true,
      status: 'listed',
      data: { groups, total: groups.length, httpStatus },
    };
  });

  register('studyGroup.manage', async (params: any = {}) => {
    const user = getCurrentUserFromStorage();
    const rawAction = String(params?.operation || params?.action || 'create').trim().toLowerCase();
    const actionAlias: Record<string, string> = {
      create_study_group: 'create',
      create_group: 'create',
      update_study_group: 'update',
      update_group: 'update',
      delete_group: 'delete',
      archive_group: 'archive',
      unarchive_group: 'unarchive',
      pin_group: 'pin',
      unpin_group: 'unpin',
      assign: 'assign_exam',
      create_assignment: 'assign_exam',
      close_assignment: 'toggle_close_assignment',
      reopen_assignment: 'toggle_close_assignment',
      toggle_assignment_close: 'toggle_close_assignment',
      announce: 'post_announcement',
      create_announcement: 'post_announcement',
      join: 'join_group',
      join_by_code: 'join_group',
      leave: 'leave_group',
      lock: 'lock_attempt',
      grade: 'grade_manual',
      grade_essay: 'grade_manual',
      regenerate_join_code: 'regenerate_code',
    };
    const action = actionAlias[rawAction] || rawAction;
    if (action === 'list') {
      const handlerParams = { ...params, action: 'list' };
      const silentSync = Boolean(params?.silentSync);
      const email = String(params?.lecturerEmail || params?.studentEmail || user.email || '').trim();
      const deltaGroups = Array.isArray(params?.deltaPayload?.groups) ? params.deltaPayload.groups : [];
      if (!params?.alreadyExecutedByBackend && email) {
        const res = await apiClient.fetch(`${API_BASE}/student/groups/lecturer?lecturer_email=${encodeURIComponent(email)}`);
        const data = await res.json().catch(() => null);
        if (res.ok) {
          const groups = Array.isArray(data?.groups) ? data.groups : [];
          if (!silentSync) {
            emitStudyGroupsSync({ action: 'list', groups });
          }
          return { ok: true, status: 'listed', data: { groups, total: groups.length, httpStatus: res.status } };
        }
      }
      if (!silentSync && deltaGroups.length > 0) {
        emitStudyGroupsSync({ action: 'list', groups: deltaGroups });
      }
      return { ok: true, status: 'listed', data: { groups: deltaGroups, total: deltaGroups.length, params: handlerParams } };
    }

    const alreadyExecuted = Boolean(params?.alreadyExecutedByBackend);
    const skipVisual = Boolean(params?.skipVisual);
    const skipNavigate = Boolean(params?.skipNavigate);
    const silentSync = Boolean(params?.silentSync);
    const delta = params?.deltaPayload;
    const groupId = String(delta?.groupId || delta?.id || delta?.group?.id || params?.groupId || params?.targetId || '').trim();
    const targetScreen = 'qgroup';

    if (!skipNavigate) {
      await navigateToScreen(targetScreen);
    }

    return await playCommandWithReplay(
      params?.visualSteps || [],
      async () => {
        let resData: any = delta && typeof delta === 'object' ? { ...delta } : null;
        let httpStatus = 200;

        if (!alreadyExecuted) {
          let endpoint = '';
          let method = 'POST';
          let body: Record<string, any> = {};

          if (action === 'create') {
            const name = String(params?.name || params?.groupName || '').trim();
            if (!name) {
              return { ok: false, status: 'invalid_params', error: 'Thiếu tên lớp học tập cần tạo.' };
            }
            endpoint = `${API_BASE}/student/groups`;
            body = {
              lecturer_id: params?.lecturerId || user.id,
              lecturer_email: params?.lecturerEmail || user.email,
              lecturer_name: params?.lecturerName || user.fullName,
              name,
              subject: params?.subject || 'Chung',
              semester: params?.semester || 'HK1 2026-2027',
              description: params?.description || '',
              join_policy: params?.joinPolicy || params?.join_policy || 'auto',
              is_public: Boolean(params?.isPublic ?? params?.is_public),
            };
          } else if (action === 'update' || action === 'archive' || action === 'unarchive' || action === 'pin' || action === 'unpin') {
            if (!groupId) {
              return { ok: false, status: 'invalid_params', error: 'Thiếu groupId để cập nhật lớp học tập.' };
            }
            endpoint = `${API_BASE}/student/groups/${encodeURIComponent(groupId)}`;
            method = 'PUT';
            body = {
              ...(params?.patch || {}),
              ...(params?.name !== undefined ? { name: params.name } : {}),
              ...(params?.subject !== undefined ? { subject: params.subject } : {}),
              ...(params?.semester !== undefined ? { semester: params.semester } : {}),
              ...(params?.description !== undefined ? { description: params.description } : {}),
              ...(action === 'archive' ? { is_archived: true } : action === 'unarchive' ? { is_archived: false } : {}),
              ...(action === 'pin' ? { is_pinned: true } : action === 'unpin' ? { is_pinned: false } : {}),
            };
          } else if (action === 'delete') {
            if (!groupId) {
              return { ok: false, status: 'invalid_params', error: 'Thiếu groupId để xóa lớp học tập.' };
            }
            endpoint = `${API_BASE}/student/groups/${encodeURIComponent(groupId)}`;
            method = 'DELETE';
          } else if (action === 'leave_group') {
            if (!groupId) {
              return { ok: false, status: 'invalid_params', error: 'Thiếu groupId để rời lớp học tập.' };
            }
            endpoint = `${API_BASE}/student/groups/${encodeURIComponent(groupId)}/leave`;
          } else if (action === 'toggle_close_assignment') {
            const asgId = String(params?.assignmentId || params?.assignment_id || '').trim();
            if (!asgId) {
              return { ok: false, status: 'invalid_params', error: 'Thiếu assignmentId để đóng/mở bài giao.' };
            }
            const toggleAct =
              rawAction === 'reopen_assignment' || params?.toggleAction === 'reopen' ? 'reopen' : 'close';
            endpoint = `${API_BASE}/student/assignments/${encodeURIComponent(asgId)}/toggle-close`;
            body = { action: toggleAct };
          } else if (action === 'delete_assignment') {
            const asgId = String(params?.assignmentId || params?.assignment_id || '').trim();
            if (!asgId) {
              return { ok: false, status: 'invalid_params', error: 'Thiếu assignmentId để xóa bài giao.' };
            }
            endpoint = `${API_BASE}/student/assignments/${encodeURIComponent(asgId)}`;
            method = 'DELETE';
          } else if (action === 'send_message') {
            const text = String(params?.message || params?.text || params?.content || '').trim();
            if (!groupId || !text) {
              return { ok: false, status: 'invalid_params', error: 'Thiếu groupId hoặc nội dung tin nhắn.' };
            }
            endpoint = `${API_BASE}/student/groups/${encodeURIComponent(groupId)}/messages`;
            body = { text, sender_name: params?.senderName || user.fullName };
          } else if (action === 'assign_exam') {
            if (!groupId || !params?.examId) {
              return { ok: false, status: 'invalid_params', error: 'Thiếu groupId hoặc examId để giao đề cho lớp.' };
            }
            endpoint = `${API_BASE}/student/assignments`;
            body = {
              group_ids: [groupId],
              lecturer_email: params?.lecturerEmail || user.email,
              exam_id: params.examId,
              title: params?.title || params?.examTitle || 'Bài ôn tập / Thi thử',
              mode: params?.mode || 'practice',
              questions: Array.isArray(params?.questions) ? params.questions : [],
              duration_minutes: Number(params?.durationMinutes ?? 30),
              max_attempts: Number(params?.maxAttempts ?? 0),
              result_policy: params?.resultPolicy || 'after_submit',
            };
          } else if (action === 'post_announcement') {
            if (!groupId || !params?.title) {
              return { ok: false, status: 'invalid_params', error: 'Thiếu groupId hoặc tiêu đề thông báo.' };
            }
            endpoint = `${API_BASE}/student/groups/${encodeURIComponent(groupId)}/announcements`;
            body = {
              author_email: params?.authorEmail || user.email,
              author_name: params?.authorName || user.fullName,
              title: String(params.title).trim(),
              content: String(params?.content || '').trim(),
            };
          } else if (action === 'member_action' || action === 'approve_member' || action === 'reject_member' || action === 'remove_member' || action === 'approve_all') {
            const memberId = String(params?.memberId || (action === 'approve_all' ? 'all' : '')).trim();
            if (!groupId || (!memberId && action !== 'approve_all')) {
              return { ok: false, status: 'invalid_params', error: 'Thiếu groupId hoặc memberId để xử lý thành viên lớp.' };
            }
            const memberAction =
              action === 'approve_all'
                ? 'approve_all'
                : action === 'member_action'
                ? String(params?.memberAction || 'approve').trim().toLowerCase()
                : action === 'approve_member'
                ? 'approve'
                : action === 'reject_member'
                ? 'reject'
                : 'remove';
            endpoint = `${API_BASE}/student/groups/${encodeURIComponent(groupId)}/members/${encodeURIComponent(memberId || 'all')}/action`;
            body = { action: memberAction };
          } else if (action === 'invite_lecturer') {
            const lecturerEmail = String(params?.lecturerEmail || params?.lecturer_email || params?.targetEmail || '').trim().toLowerCase();
            if (!groupId || !lecturerEmail) {
              return { ok: false, status: 'invalid_params', error: 'Thiếu groupId hoặc email giảng viên đồng giảng dạy.' };
            }
            endpoint = `${API_BASE}/student/groups/${encodeURIComponent(groupId)}/invite-lecturer`;
            body = {
              lecturer_email: lecturerEmail,
              ...(params?.lecturerName || params?.lecturer_name ? { lecturer_name: String(params.lecturerName || params.lecturer_name).trim() } : {}),
            };
          } else if (action === 'pin_message' || action === 'delete_message' || action === 'edit_message' || action === 'react_message') {
            const messageId = String(params?.messageId || params?.message_id || '').trim();
            if (!groupId || !messageId) {
              return { ok: false, status: 'invalid_params', error: 'Thiếu groupId hoặc messageId để thao tác tin nhắn lớp học tập.' };
            }
            const baseMsgUrl = `${API_BASE}/student/groups/${encodeURIComponent(groupId)}/messages/${encodeURIComponent(messageId)}`;
            if (action === 'pin_message') {
              endpoint = `${baseMsgUrl}/pin`;
            } else if (action === 'delete_message') {
              endpoint = baseMsgUrl;
              method = 'DELETE';
            } else if (action === 'edit_message') {
              const text = String(params?.text || params?.content || params?.message || '').trim();
              if (!text) {
                return { ok: false, status: 'invalid_params', error: 'Thiếu nội dung mới để chỉnh sửa tin nhắn.' };
              }
              endpoint = baseMsgUrl;
              method = 'PUT';
              body = { text };
            } else {
              const emoji = String(params?.emoji || '').trim();
              if (!emoji) {
                return { ok: false, status: 'invalid_params', error: 'Thiếu biểu tượng cảm xúc (emoji).' };
              }
              endpoint = `${baseMsgUrl}/react`;
              body = { emoji };
            }
          } else if (action === 'join_as_lecturer') {
            const code = String(params?.joinCode || params?.code || '').trim();
            if (!code) {
              return { ok: false, status: 'invalid_params', error: 'Thiếu mã lớp để tham gia đồng giảng dạy.' };
            }
            endpoint = `${API_BASE}/student/groups/join-as-lecturer`;
            body = {
              join_code: code,
              lecturer_id: params?.lecturerId || user.id,
              lecturer_email: params?.lecturerEmail || user.email,
              lecturer_name: params?.lecturerName || user.fullName,
            };
          } else if (action === 'join_group') {
            const code = String(params?.joinCode || params?.code || '').trim().toUpperCase();
            if (!code) {
              return { ok: false, status: 'invalid_params', error: 'Thiếu mã lớp học tập cần tham gia.' };
            }
            const isStaff = String(params?.role || '').toUpperCase() !== 'STUDENT' && Boolean(params?.asLecturer);
            endpoint = isStaff ? `${API_BASE}/student/groups/join-as-lecturer` : `${API_BASE}/student/groups/join`;
            body = isStaff
              ? { join_code: code, lecturer_id: params?.lecturerId || user.id, lecturer_email: params?.lecturerEmail || user.email, lecturer_name: params?.lecturerName || user.fullName }
              : { join_code: code, student_id: params?.studentId || user.id, student_email: params?.studentEmail || user.email, student_name: params?.studentName || user.fullName };
          } else if (action === 'lock_attempt') {
            const attemptId = String(params?.attemptId || params?.attempt_id || '').trim();
            if (!attemptId) {
              return { ok: false, status: 'invalid_params', error: 'Thiếu attemptId để khóa lượt làm bài.' };
            }
            endpoint = `${API_BASE}/student/attempts/${encodeURIComponent(attemptId)}/lock`;
            body = { reason: params?.reason || '' };
          } else if (action === 'grade_manual') {
            const attemptId = String(params?.attemptId || params?.attempt_id || '').trim();
            const qId = String(params?.questionId || params?.question_id || '').trim();
            const rawGrades = params?.grades && typeof params.grades === 'object' ? params.grades : null;
            if (!attemptId || (!qId && !rawGrades)) {
              return { ok: false, status: 'invalid_params', error: 'Thiếu attemptId hoặc questionId để chấm điểm tự luận.' };
            }
            endpoint = `${API_BASE}/student/attempts/${encodeURIComponent(attemptId)}/grade-manual`;
            body = rawGrades
              ? { grades: rawGrades }
              : {
                  grades: {
                    [qId]: {
                      score: Number(params?.score ?? 0),
                      comment: params?.comment || params?.feedback || '',
                    },
                  },
                };
          } else if (action === 'regenerate_code') {
            if (!groupId) {
              return { ok: false, status: 'invalid_params', error: 'Thiếu groupId để tạo mã lớp mới.' };
            }
            endpoint = `${API_BASE}/student/groups/${encodeURIComponent(groupId)}`;
            method = 'PUT';
            body = { regenerate_code: true };
          } else if (action === 'update_assignment') {
            const asgId = String(params?.assignmentId || params?.assignment_id || '').trim();
            if (!asgId) {
              return { ok: false, status: 'invalid_params', error: 'Thiếu assignmentId để cập nhật bài giao.' };
            }
            endpoint = `${API_BASE}/student/assignments/${encodeURIComponent(asgId)}`;
            method = 'PUT';
            body = params?.patch || {};
          } else {
            return { ok: false, status: 'invalid_params', error: `Hành động studyGroup.manage không hợp lệ: "${action}".` };
          }

          const res = await apiClient.fetch(endpoint, {
            method,
            ...(method !== 'DELETE' ? { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {}),
          });
          httpStatus = res.status;
          resData = await res.json().catch(() => null);
          if (!res.ok) {
            return {
              ok: false,
              status: 'failed',
              data: { httpStatus, response: resData },
              error: resData?.detail || resData?.message || `Thao tác lớp học tập thất bại (${httpStatus}).`,
            };
          }
        }

        const resolvedGroup = resData?.group || delta?.group;
        const resolvedGroupId = String(resolvedGroup?.id || groupId || '').trim();
        if (!silentSync) {
          emitStudyGroupsSync({
            action,
            groupId: resolvedGroupId || undefined,
            group: resolvedGroup,
            ...(action === 'delete' && resolvedGroupId ? { deletedGroupId: resolvedGroupId } : {}),
            ...(delta && typeof delta === 'object' ? delta : {}),
          });
        }
        if (!skipVisual && !params?.visualSteps) {
          await spotlightIfVisible('qgroup-sidebar-create-study-btn', 'Cập nhật Kênh học tập', 800, { skipVisual });
        }

        return {
          ok: true,
          status: action === 'create' ? 'created' : action === 'delete' ? 'deleted' : 'completed',
          data: {
            action,
            groupId: resolvedGroupId || undefined,
            group: resolvedGroup,
            httpStatus,
            response: resData,
          },
        };
      },
      { skipVisual, alreadyExecuted }
    );
  });
}
