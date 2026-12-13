function getSelectedTagCount() {
  return document.querySelectorAll('input[name="tags"]:checked').length;
}

document.addEventListener('DOMContentLoaded', () => {
  const tagError = document.getElementById('tagError');
  const form = document.getElementById('reviewForm');

  const lang = document.getElementById('language');
  const saved = window.localStorage.getItem('review_lang');
  if (lang && saved && ['en', 'hi', 'hinglish'].includes(saved)) {
    lang.value = saved;
  }
  lang?.addEventListener('change', () => {
    window.localStorage.setItem('review_lang', lang.value);
  });

  form?.addEventListener('submit', (e) => {
    const tags = Array.from(form.querySelectorAll('input[name="tags"]'));
    const tagCount = getSelectedTagCount();

    let ok = true;
    // Only validate tags if there are any tag checkboxes rendered on the page
    if (tagError && tags.length > 0) {
      if (tagCount < 1) {
        ok = false;
        tagError.classList.remove('d-none');
      } else {
        tagError.classList.add('d-none');
      }
    } else {
      tagError?.classList.add('d-none');
    }

    if (!ok) {
      e.preventDefault();
      const firstErr = document.querySelector('.text-danger:not(.d-none)');
      firstErr?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
  });
});
