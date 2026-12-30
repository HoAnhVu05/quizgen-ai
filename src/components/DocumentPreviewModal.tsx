import React, { useState, useEffect, useMemo } from 'react';
import { resolveApiUrl } from '../services/apiClient';
import { ImageLightboxView } from './docpreview/ImageLightboxView';
import { ExcelPreviewView } from './docpreview/ExcelPreviewView';
import { PdfPreviewView } from './docpreview/PdfPreviewView';
import { OfficeLiveViewer, QuicklookCard } from './docpreview/OfficeAndQuicklookView';

interface DocumentPreviewModalProps {
  isOpen: boolean;
  fileUrl: string;
  fileName: string;
  fileSize?: string;
  fileType?: string;
  initialOpenLive?: boolean;
  initialPage?: number;
  allowDownload?: boolean;
  onClose: () => void;
  onDownload: () => void;
}

export const DocumentPreviewModal: React.FC<DocumentPreviewModalProps> = ({
  isOpen,
  fileUrl,
  fileName,
  fileSize,
  fileType,
  initialOpenLive = false,
  initialPage,
  allowDownload = true,
  onClose,
  onDownload,
}) => {
  const [isLiveViewerOpen, setIsLiveViewerOpen] = useState(initialOpenLive);

  useEffect(() => {
    if (isOpen && initialOpenLive) {
      setIsLiveViewerOpen(true);
    } else if (!isOpen) {
      setIsLiveViewerOpen(false);
    }
  }, [isOpen, initialOpenLive]);

  // ── Mobile Back Gesture & History Popstate Handler ───────────────────────
  useEffect(() => {
    if (!isOpen) return;
    try {
      window.history.pushState({ modal: 'doc-preview' }, '');
    } catch {}

    const handlePopState = () => {
      onClose();
    };

    window.addEventListener('popstate', handlePopState);
    return () => {
      window.removeEventListener('popstate', handlePopState);
    };
  }, [isOpen, onClose]);

  const handleSafeClose = () => {
    try {
      if (window.history.state?.modal === 'doc-preview') {
        window.history.back();
        return;
      }
    } catch {}
    onClose();
  };

  const safeFileUrl = fileUrl || '';
  const cleanFileName = (fileName || '').split('?')[0].split('#')[0];
  const ext = cleanFileName.includes('.') ? cleanFileName.split('.').pop()?.toLowerCase() || '' : '';
  const lowerType = (fileType || '').toLowerCase();
  const isImage =
    lowerType.startsWith('image/') ||
    lowerType === 'image' ||
    ['jpg', 'jpeg', 'png', 'gif', 'webp', 'bmp', 'svg'].includes(ext);
  const isVideo =
    lowerType.startsWith('video/') ||
    ['mp4', 'webm', 'mov'].includes(ext);
  const isAudio =
    lowerType.startsWith('audio/') ||
    ['mp3', 'wav', 'ogg', 'm4a'].includes(ext);
  const isPdf = ext === 'pdf' || lowerType.includes('pdf');
  const isWord =
    ['docx', 'doc'].includes(ext) ||
    lowerType === 'docx' ||
    lowerType === 'doc' ||
    lowerType.includes('wordprocessingml') ||
    lowerType.includes('msword');
  const isExcel =
    ['xlsx', 'xls', 'csv'].includes(ext) ||
    lowerType === 'xlsx' ||
    lowerType === 'csv' ||
    lowerType.includes('spreadsheetml');
  const isPpt =
    ['pptx', 'ppt'].includes(ext) ||
    lowerType.includes('presentationml') ||
    lowerType.includes('powerpoint');
  const isText =
    ['txt', 'md', 'json', 'log'].includes(ext) ||
    lowerType.startsWith('text/');

  const resolvedFileUrl = safeFileUrl ? resolveApiUrl(safeFileUrl) : '';
  const fallbackOrigin =
    typeof window !== 'undefined' && window.location?.origin
      ? window.location.origin
      : 'http://localhost';
  const fullUrl = useMemo(() => {
    if (!resolvedFileUrl) return '';
    try {
      return new URL(resolvedFileUrl, fallbackOrigin).toString();
    } catch {
      return resolvedFileUrl;
    }
  }, [resolvedFileUrl, fallbackOrigin]);
  const googleViewerUrl = `https://docs.google.com/viewer?url=${encodeURIComponent(
    fullUrl
  )}&embedded=true`;

  if (!isOpen || !safeFileUrl) return null;

  // ── 1. IMAGE LIGHTBOX (Ultra-clean Floating View) ──────────────────────────
  if (isImage) {
    return (
      <ImageLightboxView
        fileUrl={resolvedFileUrl}
        fileName={fileName}
        allowDownload={allowDownload}
        handleSafeClose={handleSafeClose}
        onDownload={onDownload}
      />
    );
  }

  // ── 2. NATIVE EXCEL SPREADSHEET VIEWER (100% Client-side, Blazing Fast) ───
  if (isExcel) {
    return (
      <ExcelPreviewView
        isOpen={isOpen}
        safeFileUrl={safeFileUrl}
        resolvedFileUrl={resolvedFileUrl}
        fileName={fileName}
        fileSize={fileSize}
        ext={ext}
        allowDownload={allowDownload}
        handleSafeClose={handleSafeClose}
        onDownload={onDownload}
      />
    );
  }

  // ── 3. PDF VIEWER (Direct clean embedded reader) ──────────────────────────
  if (isPdf) {
    return (
      <PdfPreviewView
        isOpen={isOpen}
        safeFileUrl={safeFileUrl}
        resolvedFileUrl={resolvedFileUrl}
        fileName={fileName}
        fileSize={fileSize}
        initialPage={initialPage}
        allowDownload={allowDownload}
        handleSafeClose={handleSafeClose}
        onDownload={onDownload}
      />
    );
  }

  // ── 4. NATIVE OFFICE / TEXT / MEDIA VIEWER ───────────────────────────────
  if (isLiveViewerOpen) {
    return (
      <OfficeLiveViewer
        fileName={fileName}
        resolvedFileUrl={resolvedFileUrl}
        googleViewerUrl={googleViewerUrl}
        ext={ext}
        isWord={isWord}
        isPpt={isPpt}
        isVideo={isVideo}
        isAudio={isAudio}
        isText={isText}
        allowDownload={allowDownload}
        onBack={() => setIsLiveViewerOpen(false)}
        handleSafeClose={handleSafeClose}
        onDownload={onDownload}
      />
    );
  }

  // ── 5. AIRY & LUXURIOUS QUICKLOOK CARD ───────────────────────────────────
  return (
    <QuicklookCard
      fileName={fileName}
      fileSize={fileSize}
      resolvedFileUrl={resolvedFileUrl}
      isWord={isWord}
      isPpt={isPpt}
      isVideo={isVideo}
      isAudio={isAudio}
      isText={isText}
      allowDownload={allowDownload}
      onOpenLiveViewer={() => setIsLiveViewerOpen(true)}
      handleSafeClose={handleSafeClose}
      onDownload={onDownload}
    />
  );
};
