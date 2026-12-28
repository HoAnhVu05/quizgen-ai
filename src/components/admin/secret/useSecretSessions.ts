import { useState, useRef } from 'react';
import { apiClient, API_BASE } from '../../../services/apiClient';
import type { WorkspaceSession } from './secretMarkdown';

export function useSecretSessions() {
  const [sessions, setSessions] = useState<WorkspaceSession[]>([]);
  const [selectedSessionId, setSelectedSessionId] = useState<string | null>(null);
  const selectedSessionIdRef = useRef<string | null>(null);
  const [showSessionDrawer, setShowSessionDrawer] = useState(false);
  const [isCreatingNewSession, setIsCreatingNewSession] = useState(false);
  const [editingSessionId, setEditingSessionId] = useState<string | null>(null);
  const [editingTitleText, setEditingTitleText] = useState<string>('');
  const [isRenaming, setIsRenaming] = useState(false);
  const [isDeletingSessionId, setIsDeletingSessionId] = useState<string | null>(null);
  const [pendingDeleteSession, setPendingDeleteSession] = useState<{ id: string; title: string } | null>(null);

  const fetchSessions = async () => {
    try {
      const res = await apiClient.fetch(`${API_BASE}/agent-bridge/sessions`);
      if (res.ok) {
        const data = await res.json();
        if (Array.isArray(data.sessions)) {
          setSessions(data.sessions);
          if (!selectedSessionIdRef.current && data.currentSessionId) {
            setSelectedSessionId(data.currentSessionId);
            selectedSessionIdRef.current = data.currentSessionId;
          }
        }
      }
    } catch {}
  };

  const handleRenameSession = async (sessionId: string, newTitle: string) => {
    if (!newTitle.trim()) {
      setEditingSessionId(null);
      return;
    }
    setIsRenaming(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/agent-bridge/session/rename`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ sessionId, title: newTitle.trim() }),
      });
      if (res.ok) {
        setEditingSessionId(null);
        await fetchSessions();
      }
    } catch {} finally {
      setIsRenaming(false);
    }
  };

  const handleDeleteSession = (sessionId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    const s = sessions.find((item) => item.id === sessionId);
    setPendingDeleteSession({ id: sessionId, title: s?.title || sessionId });
  };

  const executeDeleteSession = async (sessionId: string, onDeletedActive: () => void) => {
    setIsDeletingSessionId(sessionId);
    try {
      const res = await apiClient.fetch(`${API_BASE}/agent-bridge/session/delete`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ sessionId }),
      });
      if (res.ok) {
        if (selectedSessionIdRef.current === sessionId) {
          setSelectedSessionId(null);
          selectedSessionIdRef.current = null;
          onDeletedActive();
        }
        await fetchSessions();
      }
    } catch {} finally {
      setIsDeletingSessionId(null);
      setPendingDeleteSession(null);
    }
  };

  return {
    sessions,
    selectedSessionId,
    setSelectedSessionId,
    selectedSessionIdRef,
    showSessionDrawer,
    setShowSessionDrawer,
    isCreatingNewSession,
    setIsCreatingNewSession,
    editingSessionId,
    setEditingSessionId,
    editingTitleText,
    setEditingTitleText,
    isRenaming,
    isDeletingSessionId,
    pendingDeleteSession,
    setPendingDeleteSession,
    fetchSessions,
    handleRenameSession,
    handleDeleteSession,
    executeDeleteSession,
  };
}
