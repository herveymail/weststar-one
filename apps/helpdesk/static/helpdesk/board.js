// Help desk board: drag a card onto another column to change the ticket's status.
// The change goes through the same save as the ticket page, so every rule (sign-off, business hours…) still applies;
// the page then reloads and shows any message about why a change wasn't made.
(function () {
  const board = document.querySelector('[data-board]');
  if (!board) return;
  let dragged = null;
  board.addEventListener('dragstart', (e) => {
    const card = e.target.closest('.kb-card[draggable]');
    if (!card) return;
    dragged = card; card.classList.add('dragging');
    e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', card.dataset.ticket);
  });
  board.addEventListener('dragend', () => {
    if (dragged) dragged.classList.remove('dragging');
    dragged = null; board.querySelectorAll('.kb-col.over').forEach((c) => c.classList.remove('over'));
  });
  board.addEventListener('dragover', (e) => {
    const col = e.target.closest('.kb-col[data-status]');
    if (!col || !dragged) return;
    e.preventDefault(); e.dataTransfer.dropEffect = 'move';
    board.querySelectorAll('.kb-col.over').forEach((c) => c !== col && c.classList.remove('over'));
    col.classList.add('over');
  });
  board.addEventListener('drop', (e) => {
    const col = e.target.closest('.kb-col[data-status]');
    if (!col || !dragged) return;
    e.preventDefault();
    const card = dragged, from = card.closest('.kb-col');
    col.classList.remove('over');
    if (from === col) return;
    col.querySelector('.kb-cards').prepend(card); card.classList.add('saving');
    window.htmx.ajax('POST', '/tickets/' + card.dataset.ticket + '/update/', { source: board, swap: 'none', values: { status: col.dataset.status } })
      .catch(() => window.location.reload());
  });
})();
