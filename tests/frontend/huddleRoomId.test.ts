import { describe, expect, it } from 'vitest';
import { getCanonicalHuddleRoomId, sanitizeHuddleId } from '../../src/utils/huddleRoomId';
import { parsePeerIdentity } from '../../src/components/qgroup/livekitHuddleClient';

describe('huddleRoomId', () => {
  it('sanitizes arbitrary identifiers into lowercase alphanumeric/underscore slugs', () => {
    expect(sanitizeHuddleId('  Vu.Ha@UT.edu.vn  ')).toBe('vu_ha_ut_edu_vn');
  });

  it('resolves symmetric canonical DM room IDs regardless of caller/callee ordering', () => {
    const roomAtoB = getCanonicalHuddleRoomId({
      isDirect: true,
      callerEmail: 'b@uth.edu.vn',
      directPartnerEmail: 'a@uth.edu.vn',
    });
    const roomBtoA = getCanonicalHuddleRoomId({
      isDirect: true,
      callerEmail: 'a@uth.edu.vn',
      directPartnerEmail: 'b@uth.edu.vn',
    });
    expect(roomAtoB).toBe('dm_a_uth_edu_vn_b_uth_edu_vn');
    expect(roomAtoB).toBe(roomBtoA);
  });

  it('uses stable group ID/code for non-direct channels', () => {
    const groupRoom = getCanonicalHuddleRoomId({
      isDirect: false,
      id: 'qg-101',
    });
    expect(groupRoom).toContain('qg_101');
  });

  it('extracts email cleanly from LiveKit peer identities even with underscores before @', () => {
    const withSuffix = parsePeerIdentity({ identity: 'ho_anh_vu@uth.edu.vn_x9k2p1', name: 'Hồ Anh Vũ' });
    expect(withSuffix.email).toBe('ho_anh_vu@uth.edu.vn');
    expect(withSuffix.name).toBe('Hồ Anh Vũ');

    const withoutSuffix = parsePeerIdentity({ identity: 'ho_anh_vu@uth.edu.vn' });
    expect(withoutSuffix.email).toBe('ho_anh_vu@uth.edu.vn');
    expect(withoutSuffix.name).toBe('ho_anh_vu');
  });
});
