/* Interacción Kanban ligera en JavaScript Vanilla con protección CSRF */
(function () {
  const board = document.getElementById('kanban-board');
  const csrfInput = document.querySelector('#kanban-csrf-form input[name="csrfmiddlewaretoken"]');
  if (!board || !csrfInput) return;

  const csrfToken = csrfInput.value;
  let tarjetaArrastrada = null;

  function formatearUSD(valor) {
    return '$' + valor.toLocaleString('en-US', {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    });
  }

  function actualizarColumna(columna) {
    if (!columna) return;
    const cardsContainer = columna.querySelector('.kanban-cards');
    const tarjetas = cardsContainer ? cardsContainer.querySelectorAll('.kanban-card') : [];
    const contadorEl = columna.querySelector('.js-kanban-count');
    const montoEl = columna.querySelector('.js-kanban-monto');
    const vacioEl = columna.querySelector('.js-kanban-empty');

    let suma = 0;
    tarjetas.forEach(function (card) {
      const val = parseFloat(card.getAttribute('data-valor') || '0');
      if (Number.isFinite(val)) suma += val;
    });

    if (contadorEl) contadorEl.textContent = String(tarjetas.length);
    if (montoEl) montoEl.textContent = formatearUSD(Math.round(suma * 100) / 100);
    if (vacioEl) {
      vacioEl.classList.toggle('d-none', tarjetas.length > 0);
    }
  }

  async function moverTarjeta(card, nuevaEtapaId) {
    const columnaOrigen = card.closest('.kanban-column');
    const columnaDestino = board.querySelector('.kanban-column[data-etapa-id="' + nuevaEtapaId + '"]');
    if (!columnaDestino || columnaOrigen === columnaDestino) return;

    const url = card.getAttribute('data-mover-url');
    const select = card.querySelector('.js-kanban-select-etapa');
    const etapaAnteriorId = columnaOrigen ? columnaOrigen.getAttribute('data-etapa-id') : '';

    if (select) select.disabled = true;

    try {
      const resp = await fetch(url, {
        method: 'POST',
        headers: {
          'X-CSRFToken': csrfToken,
          'X-Requested-With': 'XMLHttpRequest',
          'Accept': 'application/json',
          'Content-Type': 'application/x-www-form-urlencoded',
        },
        body: new URLSearchParams({ etapa_id: String(nuevaEtapaId) }),
      });

      if (!resp.ok) {
        throw new Error('HTTP ' + resp.status);
      }

      const data = await resp.json();
      if (!data.ok) {
        throw new Error(data.error || 'Error al mover prospecto');
      }

      const destinoCards = columnaDestino.querySelector('.kanban-cards');
      if (destinoCards) {
        destinoCards.prepend(card);
      }
      if (select) {
        select.value = String(nuevaEtapaId);
      }

      actualizarColumna(columnaOrigen);
      actualizarColumna(columnaDestino);
    } catch (err) {
      if (select && etapaAnteriorId) {
        select.value = etapaAnteriorId;
      }
      window.alert('No se pudo actualizar la etapa del prospecto. Recarga la página e intenta nuevamente.');
    } finally {
      if (select) select.disabled = false;
    }
  }

  board.addEventListener('change', function (evento) {
    if (!evento.target.matches('.js-kanban-select-etapa')) return;
    const card = evento.target.closest('.kanban-card');
    if (card && evento.target.value) {
      moverTarjeta(card, evento.target.value);
    }
  });

  board.addEventListener('dragstart', function (evento) {
    const card = evento.target.closest('.kanban-card');
    if (!card) return;
    tarjetaArrastrada = card;
    card.classList.add('kanban-dragging');
    if (evento.dataTransfer) {
      evento.dataTransfer.effectAllowed = 'move';
      evento.dataTransfer.setData('text/plain', card.getAttribute('data-prospecto-id') || '');
    }
  });

  board.addEventListener('dragend', function () {
    if (tarjetaArrastrada) {
      tarjetaArrastrada.classList.remove('kanban-dragging');
      tarjetaArrastrada = null;
    }
    board.querySelectorAll('.kanban-column.kanban-drop-active').forEach(function (col) {
      col.classList.remove('kanban-drop-active');
    });
  });

  board.addEventListener('dragover', function (evento) {
    const columna = evento.target.closest('.kanban-column');
    if (!columna || !tarjetaArrastrada) return;
    evento.preventDefault();
    if (evento.dataTransfer) {
      evento.dataTransfer.dropEffect = 'move';
    }
    columna.classList.add('kanban-drop-active');
  });

  board.addEventListener('dragleave', function (evento) {
    const columna = evento.target.closest('.kanban-column');
    if (!columna) return;
    if (!columna.contains(evento.relatedTarget)) {
      columna.classList.remove('kanban-drop-active');
    }
  });

  board.addEventListener('drop', function (evento) {
    const columna = evento.target.closest('.kanban-column');
    if (!columna || !tarjetaArrastrada) return;
    evento.preventDefault();
    columna.classList.remove('kanban-drop-active');
    const nuevaEtapaId = columna.getAttribute('data-etapa-id');
    if (nuevaEtapaId) {
      moverTarjeta(tarjetaArrastrada, nuevaEtapaId);
    }
  });
})();
