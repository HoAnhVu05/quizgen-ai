export const ADMIN_ACTION_TYPE_ALIAS_MAP: Record<string, { type: string; subAct?: string }> = {
  pin_post: { type: 'moderate_forum', subAct: 'pin' },
  pin_forum_post: { type: 'moderate_forum', subAct: 'pin' },
  forum_pin: { type: 'moderate_forum', subAct: 'pin' },
  unpin_post: { type: 'moderate_forum', subAct: 'unpin' },
  unpin_forum_post: { type: 'moderate_forum', subAct: 'unpin' },
  hide_post: { type: 'moderate_forum', subAct: 'hide' },
  hide_forum_post: { type: 'moderate_forum', subAct: 'hide' },
  unhide_post: { type: 'moderate_forum', subAct: 'unhide' },
  unhide_forum_post: { type: 'moderate_forum', subAct: 'unhide' },
  delete_post: { type: 'moderate_forum', subAct: 'delete' },
  delete_forum_post: { type: 'moderate_forum', subAct: 'delete' },
  edit_post: { type: 'moderate_forum', subAct: 'update' },
  edit_forum_post: { type: 'moderate_forum', subAct: 'update' },
  update_forum_post: { type: 'moderate_forum', subAct: 'update' },
  lock_forum_comments: { type: 'moderate_forum', subAct: 'lock_comments' },
  unlock_forum_comments: { type: 'moderate_forum', subAct: 'unlock_comments' },
  moderate_forum_post: { type: 'moderate_forum' },
  forum_action: { type: 'moderate_forum' },
  add_forum_comment: { type: 'forum_comment', subAct: 'comment' },
  reply_forum_post: { type: 'forum_comment', subAct: 'comment' },
  pin_qgroup_message: { type: 'qgroup_message', subAct: 'pin_message' },
  unpin_qgroup_message: { type: 'qgroup_message', subAct: 'unpin_message' },
  delete_qgroup_message: { type: 'qgroup_message', subAct: 'delete_message' },
  send_qgroup_message: { type: 'qgroup_message', subAct: 'send_message' },
  add_qgroup_member: { type: 'qgroup_member', subAct: 'add_member' },
  remove_qgroup_member: { type: 'qgroup_member', subAct: 'remove_member' },
  delete_qgroup: { type: 'moderate_qgroup', subAct: 'delete' },
  lock_qgroup: { type: 'moderate_qgroup', subAct: 'lock' },
  unlock_qgroup: { type: 'moderate_qgroup', subAct: 'unlock' },
  edit_qgroup: { type: 'moderate_qgroup', subAct: 'update' },
  update_qgroup: { type: 'moderate_qgroup', subAct: 'update' },
};

const ADMIN_THEME_MAP: Record<string, string> = {
  default: 'default', 'mặc định': 'default', 'mac dinh': 'default',
  spring: 'spring', 'tết': 'spring', 'mùa xuân': 'spring',
  summer: 'summer', 'mùa hạ': 'summer', 'mùa hè': 'summer',
  autumn: 'autumn', 'mùa thu': 'autumn', winter: 'winter', 'mùa đông': 'winter',
  victory_30_4: 'victory_30_4', '30/4': 'victory_30_4', '30-4': 'victory_30_4',
  national_day_2_9: 'national_day_2_9', '2/9': 'national_day_2_9', '2-9': 'national_day_2_9',
};

export function resolveAdminThemeId(raw: unknown): string {
  const rawTheme = String(raw || 'default').trim().toLowerCase();
  return ADMIN_THEME_MAP[rawTheme] || Object.entries(ADMIN_THEME_MAP).find(([k]) => rawTheme.includes(k))?.[1] || 'default';
}
