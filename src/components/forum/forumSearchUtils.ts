import {
  ForumPost,
  removeVietnameseTones,
  splitCamelCase,
  VIETNAMESE_HONORIFICS,
} from './forumTypesAndData';

export type ForumCategoryFilter = 'all' | 'exam' | 'qa' | 'textbook';

export function filterForumPosts(
  posts: ForumPost[],
  selectedCategory: ForumCategoryFilter,
  filterWithFileOnly: boolean,
  searchQuery: string
): ForumPost[] {
  return posts.filter((p) => {
    if (selectedCategory !== 'all' && p.category !== selectedCategory) {
      return false;
    }

    if (filterWithFileOnly && !p.attachmentFileName && !p.imageUrl && !p.videoUrl && !p.linkUrl) {
      return false;
    }

    if (searchQuery.trim()) {
      const qNorm = removeVietnameseTones(searchQuery);
      const rawTokens = qNorm.split(' ').filter(Boolean);
      if (rawTokens.length === 0) return true;

      let searchTokens = rawTokens;
      const meaningfulTokens = rawTokens.filter((t) => !VIETNAMESE_HONORIFICS.has(t));
      if (meaningfulTokens.length > 0) {
        searchTokens = meaningfulTokens;
      }

      const authorNorm = removeVietnameseTones(`${p.authorTitle || ''} ${p.authorName || ''} ${p.authorRole || ''}`);
      const authorWords = authorNorm.split(' ').filter(Boolean);

      const titleNorm = removeVietnameseTones(p.title || '');
      const titleWords = titleNorm.split(' ').filter(Boolean);

      const tagsExpanded = (p.tags || []).map((t) => splitCamelCase(t)).join(' ');
      const tagsNorm = removeVietnameseTones(tagsExpanded);
      const tagsWords = tagsNorm.split(' ').filter(Boolean);

      const contentNorm = removeVietnameseTones(p.content || '');
      const contentWords = contentNorm.split(' ').filter(Boolean);

      const deptNorm = removeVietnameseTones(p.department || '');
      const deptWords = deptNorm.split(' ').filter(Boolean);

      const commentsNorm = removeVietnameseTones(
        (p.comments || []).map((c) => `${c.authorTitle || ''} ${c.authorName || ''} ${c.content || ''}`).join(' ')
      );
      const commentsWords = commentsNorm.split(' ').filter(Boolean);

      const fullTextNorm = `${authorNorm} ${titleNorm} ${contentNorm} ${deptNorm} ${tagsNorm} ${commentsNorm}`;

      if (
        fullTextNorm.includes(` ${qNorm} `) ||
        fullTextNorm.startsWith(`${qNorm} `) ||
        fullTextNorm.endsWith(` ${qNorm}`) ||
        fullTextNorm === qNorm
      ) {
        return true;
      }

      const allTokensMatch = searchTokens.every((tok) => {
        if (authorWords.includes(tok)) return true;
        if (titleWords.includes(tok) || tagsWords.includes(tok)) return true;
        if (commentsWords.includes(tok) || deptWords.includes(tok)) return true;
        if (contentWords.includes(tok)) return true;
        if ((p.tags || []).some((t) => removeVietnameseTones(t) === tok)) return true;
        if (tok.length >= 5 && fullTextNorm.includes(tok)) return true;
        return false;
      });

      if (!allTokensMatch) {
        return false;
      }
    }

    return true;
  });
}
