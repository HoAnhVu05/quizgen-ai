import React from 'react';
import { BookOpen, LifeBuoy, MessageSquare, PlusCircle } from 'lucide-react';
import { ImageLightboxModal } from './ImageLightboxModal';
import { SupportCenterScreenProps } from './support/supportTypes';
import { useSupportCenterState } from './support/useSupportCenterState';
import { useSupportTicketActions } from './support/useSupportTicketActions';
import { SupportFaqSection } from './support/SupportFaqSection';
import { SupportTicketListView } from './support/SupportTicketListView';
import { SupportTicketDetailView } from './support/SupportTicketDetailView';
import { SupportCreateTicketForm } from './support/SupportCreateTicketForm';

export const SupportCenterScreen: React.FC<SupportCenterScreenProps> = ({
  currentUser,
}) => {
  const s = useSupportCenterState(currentUser);
  const actions = useSupportTicketActions(currentUser, s);

  const selectedCategoryObj = s.categories.find((c) => c.id === s.selectedCategoryId) || null;
  const filteredArticles = s.articles.filter((a) => {
    const matchesCategory = !s.selectedCategoryId || a.category_id === s.selectedCategoryId;
    const q = s.searchQuery.trim().toLowerCase();
    const matchesSearch =
      !q ||
      a.title.toLowerCase().includes(q) ||
      (a.tags && a.tags.toLowerCase().includes(q)) ||
      a.content_markdown.toLowerCase().includes(q);
    return matchesCategory && matchesSearch;
  });

  const openCreateTab = () => {
    s.setSubmitSuccess(false);
    s.setSubmitErrorMessage('');
    s.setActiveTab('create_ticket');
    s.handleBackToList();
  };

  return (
    <div
      data-testid="support-main-screen"
      className="flex-1 h-full overflow-y-auto bg-slate-50/70 text-slate-800 flex flex-col font-sans select-text"
    >
      {/* ─── Top Academic Header (Matching Notion / Canvas UI Style) ─── */}
      <header className="px-6 py-5 border-b border-slate-200/90 bg-white/90 backdrop-blur-md sticky top-0 z-30 shadow-sm">
        <div className="max-w-6xl mx-auto flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
          <div className="flex items-center gap-3.5">
            <div className="w-10 h-10 rounded-2xl bg-teal-50 border border-teal-200 text-[#008689] flex items-center justify-center shadow-sm shrink-0">
              <LifeBuoy className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-lg font-extrabold tracking-tight text-slate-900">
                  Trung Tâm Hỗ Trợ &amp; Cẩm Nang Học Thuật
                </h1>
                <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-50 text-emerald-700 border border-emerald-200">
                  SLA Active
                </span>
              </div>
              <p className="text-xs text-slate-500 mt-0.5">
                Giải quyết trực tiếp sự cố bóc tách giáo trình, công thức LaTeX, in ấn phiếu OMR và tài khoản
              </p>
            </div>
          </div>

          {/* Tab Switcher */}
          <div className="flex items-center gap-1.5 bg-slate-100 p-1 rounded-xl border border-slate-200/80">
            <button
              type="button"
              data-testid="support-tab-faq-btn"
              onClick={() => {
                s.setActiveTab('faq');
                s.handleBackToList();
              }}
              className={`flex items-center gap-2 px-3 py-1.5 rounded-lg text-xs font-bold transition-all cursor-pointer ${
                s.activeTab === 'faq'
                  ? 'bg-white text-[#008689] shadow-sm'
                  : 'text-slate-600 hover:text-slate-900 hover:bg-white/60'
              }`}
            >
              <BookOpen className="w-3.5 h-3.5" />
              <span>Cẩm nang FAQ</span>
            </button>

            <button
              type="button"
              data-testid="support-tab-my-tickets-btn"
              onClick={() => {
                s.setActiveTab('my_tickets');
                s.handleBackToList();
                void s.fetchTickets();
              }}
              className={`flex items-center gap-2 px-3 py-1.5 rounded-lg text-xs font-bold transition-all relative cursor-pointer ${
                s.activeTab === 'my_tickets'
                  ? 'bg-white text-[#008689] shadow-sm'
                  : 'text-slate-600 hover:text-slate-900 hover:bg-white/60'
              }`}
            >
              <MessageSquare className="w-3.5 h-3.5" />
              <span>Phiếu của tôi</span>
              {s.tickets.length > 0 && (
                <span className="px-1.5 py-0.5 rounded-full bg-[#008689] text-white text-[10px] font-black">
                  {s.tickets.length}
                </span>
              )}
            </button>

            <button
              type="button"
              data-testid="support-tab-create-ticket-btn"
              onClick={openCreateTab}
              className={`flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-bold transition-all cursor-pointer ${
                s.activeTab === 'create_ticket'
                  ? 'bg-[#008689] text-white shadow-sm'
                  : 'bg-teal-50 text-[#008689] border border-teal-200/80 hover:bg-teal-100/60'
              }`}
            >
              <PlusCircle className="w-3.5 h-3.5" />
              <span>Tạo phiếu mới</span>
            </button>
          </div>
        </div>
      </header>

      {/* ─── Main Content Container ─── */}
      <div className="flex-1 max-w-6xl w-full mx-auto p-6 space-y-6">
        {s.activeTab === 'faq' && (
          <SupportFaqSection
            categories={s.categories}
            filteredArticles={filteredArticles}
            selectedCategoryId={s.selectedCategoryId}
            setSelectedCategoryId={s.setSelectedCategoryId}
            selectedCategoryObj={selectedCategoryObj}
            selectedArticle={s.selectedArticle}
            setSelectedArticle={s.setSelectedArticle}
            searchQuery={s.searchQuery}
            setSearchQuery={s.setSearchQuery}
            helpfulVotedIds={s.helpfulVotedIds}
            helpfulVotingId={s.helpfulVotingId}
            helpfulFeedback={s.helpfulFeedback}
            onVoteHelpful={() => void actions.handleVoteFaqHelpful()}
          />
        )}

        {s.activeTab === 'my_tickets' && (
          <div>
            {s.selectedTicket ? (
              <SupportTicketDetailView
                currentUser={currentUser}
                selectedTicket={s.selectedTicket}
                onBackToList={s.handleBackToList}
                onUpdateStatus={(status) => void s.handleUpdateTicketStatus(status)}
                onOpenLightbox={(url, caption) => {
                  s.setLightboxImageUrl(url);
                  s.setLightboxCaption(caption);
                }}
                replyMessage={s.replyMessage}
                setReplyMessage={s.setReplyMessage}
                replyPreviews={s.replyPreviews}
                replyFileInputRef={s.replyFileInputRef}
                appendReplyFiles={s.appendReplyFiles}
                removeReplyFile={s.removeReplyFile}
                replyFilesCount={s.replyFiles.length}
                isSendingReply={s.isSendingReply}
                onSendReply={() => void actions.handleSendReply()}
                csatRating={s.csatRating}
                setCsatRating={s.setCsatRating}
                csatHover={s.csatHover}
                setCsatHover={s.setCsatHover}
                csatComment={s.csatComment}
                setCsatComment={s.setCsatComment}
                isSubmittingCsat={s.isSubmittingCsat}
                onSubmitCsat={() => void actions.handleSubmitCsatFeedback()}
              />
            ) : (
              <SupportTicketListView
                tickets={s.tickets}
                isRefreshingTickets={s.isRefreshingTickets}
                onRefresh={() => void s.fetchTickets(false)}
                onCreateNew={() => {
                  s.setSubmitSuccess(false);
                  s.setSubmitErrorMessage('');
                  s.setActiveTab('create_ticket');
                }}
                onSelectTicket={s.handleSelectTicket}
              />
            )}
          </div>
        )}

        {s.activeTab === 'create_ticket' && (
          <SupportCreateTicketForm
            currentUser={currentUser}
            submitSuccess={s.submitSuccess}
            submitErrorMessage={s.submitErrorMessage}
            formSubject={s.formSubject}
            setFormSubject={s.setFormSubject}
            formCategory={s.formCategory}
            setFormCategory={s.setFormCategory}
            formPriority={s.formPriority}
            setFormPriority={s.setFormPriority}
            formDescription={s.formDescription}
            setFormDescription={s.setFormDescription}
            isDraggingCreate={s.isDraggingCreate}
            setIsDraggingCreate={s.setIsDraggingCreate}
            createFileInputRef={s.createFileInputRef}
            appendCreateFiles={s.appendCreateFiles}
            removeCreateFile={s.removeCreateFile}
            createPreviews={s.createPreviews}
            aiTip={s.aiTip}
            isSubmitting={s.isSubmitting}
            onCancel={() => s.setActiveTab('faq')}
            onSubmit={actions.handleCreateTicket}
            onOpenLightbox={(url, caption) => {
              s.setLightboxImageUrl(url);
              s.setLightboxCaption(caption);
            }}
          />
        )}
      </div>

      {s.lightboxImageUrl && (
        <ImageLightboxModal
          isOpen={!!s.lightboxImageUrl}
          imageUrl={s.lightboxImageUrl}
          imageCaption={s.lightboxCaption}
          title="Minh chứng Ảnh chụp Sự cố &amp; Lỗi Kỹ thuật"
          onClose={() => {
            s.setLightboxImageUrl(null);
            s.setLightboxCaption('');
          }}
        />
      )}
    </div>
  );
};
