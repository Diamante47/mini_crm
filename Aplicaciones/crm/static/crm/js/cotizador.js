/* Constructor dinámico de ítems y cálculo en vivo de proforma (JavaScript Vanilla) */
(function () {
  const tbody = document.getElementById('items-tbody');
  const btnAgregar = document.getElementById('btn-agregar-item');
  const template = document.getElementById('item-row-template');
  const inputAnticipo = document.getElementById('id_porcentaje_anticipo');
  const selectTipoIva = document.getElementById('id_tipo_iva');

  const lblSubtotalLabel = document.getElementById('resumen-subtotal-label');
  const lblSubtotal = document.getElementById('resumen-subtotal');
  const lblIvaLabel = document.getElementById('resumen-iva-label');
  const lblIva = document.getElementById('resumen-iva');
  const lblTotal = document.getElementById('resumen-total');
  const lblPorcentajeAnticipo = document.getElementById('resumen-porcentaje-anticipo');
  const lblAnticipo = document.getElementById('resumen-anticipo');
  const lblSaldo = document.getElementById('resumen-saldo');

  if (!tbody || !btnAgregar || !template) return;

  const TASA_IVA = 0.15;

  function redondear(valor) {
    return Math.round((valor + Number.EPSILON) * 100) / 100;
  }

  function parseNumero(valor) {
    if (typeof valor !== 'string') return 0;
    const limpio = valor.trim().replace(/\s+/g, '');
    if (!limpio) return 0;

    let normalizado = limpio;
    if (normalizado.includes(',') && normalizado.includes('.')) {
      if (normalizado.lastIndexOf(',') > normalizado.lastIndexOf('.')) {
        normalizado = normalizado.replace(/\./g, '').replace(',', '.');
      } else {
        normalizado = normalizado.replace(/,/g, '');
      }
    } else if (normalizado.includes(',')) {
      normalizado = normalizado.replace(',', '.');
    }

    if (!/^\d*\.?\d*$/.test(normalizado) || normalizado === '.') {
      return 0;
    }

    const num = parseFloat(normalizado);
    return Number.isFinite(num) && num >= 0 ? num : 0;
  }

  function formatearUSD(valor) {
    const seguro = Number.isFinite(valor) ? valor : 0;
    return '$' + seguro.toLocaleString('en-US', {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    });
  }

  function actualizarEstadoBotonesEliminar() {
    const filas = tbody.querySelectorAll('.item-row');
    filas.forEach(function (fila) {
      const btn = fila.querySelector('.btn-eliminar-item');
      if (btn) {
        btn.disabled = filas.length <= 1;
      }
    });
  }

  function recalcularTodo() {
    let sumaItems = 0;
    const filas = tbody.querySelectorAll('.item-row');

    filas.forEach(function (fila, indice) {
      const numEl = fila.querySelector('.item-index');
      if (numEl) numEl.textContent = String(indice + 1);

      const inputCant = fila.querySelector('.js-cantidad');
      const inputPrecio = fila.querySelector('.js-precio');
      const celdaSubtotal = fila.querySelector('.js-item-subtotal');

      const cantidad = parseNumero(inputCant ? inputCant.value : '0');
      const precio = parseNumero(inputPrecio ? inputPrecio.value : '0');
      const subtotalFila = redondear(cantidad * precio);

      sumaItems += subtotalFila;
      if (celdaSubtotal) {
        celdaSubtotal.textContent = formatearUSD(subtotalFila);
      }
    });

    sumaItems = redondear(sumaItems);
    const tipoIva = selectTipoIva ? selectTipoIva.value : 'SIN_IVA';

    let subtotal = sumaItems;
    let ivaMonto = 0;
    let total = sumaItems;
    let etiquetaSubtotal = 'Subtotal';
    let etiquetaIva = 'IVA (Sin IVA / RIMPE)';

    if (tipoIva === 'MAS_IVA_15') {
      subtotal = sumaItems;
      ivaMonto = redondear(subtotal * TASA_IVA);
      total = redondear(subtotal + ivaMonto);
      etiquetaSubtotal = 'Subtotal';
      etiquetaIva = 'IVA (15%)';
    } else if (tipoIva === 'INCLUYE_IVA') {
      total = sumaItems;
      subtotal = redondear(total / (1 + TASA_IVA));
      ivaMonto = redondear(total - subtotal);
      etiquetaSubtotal = 'Subtotal (base sin IVA)';
      etiquetaIva = 'IVA (15% incluido)';
    }

    const porcentaje = Math.min(100, Math.max(0, parseNumero(inputAnticipo ? inputAnticipo.value : '50')));
    const anticipo = redondear(total * (porcentaje / 100));
    const saldo = redondear(total - anticipo);

    if (lblSubtotalLabel) lblSubtotalLabel.textContent = etiquetaSubtotal;
    if (lblSubtotal) lblSubtotal.textContent = formatearUSD(subtotal);
    if (lblIvaLabel) lblIvaLabel.textContent = etiquetaIva;
    if (lblIva) lblIva.textContent = formatearUSD(ivaMonto);
    if (lblTotal) lblTotal.textContent = formatearUSD(total);
    if (lblPorcentajeAnticipo) lblPorcentajeAnticipo.textContent = porcentaje.toFixed(0);
    if (lblAnticipo) lblAnticipo.textContent = formatearUSD(anticipo);
    if (lblSaldo) lblSaldo.textContent = formatearUSD(saldo);

    actualizarEstadoBotonesEliminar();
  }

  function agregarFila() {
    const fragmento = template.content.cloneNode(true);
    tbody.appendChild(fragmento);
    const nuevaFila = tbody.lastElementChild;
    const campoDesc = nuevaFila ? nuevaFila.querySelector('.js-descripcion') : null;
    if (campoDesc) campoDesc.focus();
    recalcularTodo();
  }

  btnAgregar.addEventListener('click', agregarFila);

  tbody.addEventListener('input', function (evento) {
    if (evento.target.matches('.js-cantidad, .js-precio')) {
      recalcularTodo();
    }
  });

  tbody.addEventListener('click', function (evento) {
    const btnEliminar = evento.target.closest('.btn-eliminar-item');
    if (!btnEliminar) return;
    const filas = tbody.querySelectorAll('.item-row');
    if (filas.length > 1) {
      btnEliminar.closest('.item-row').remove();
      recalcularTodo();
    }
  });

  if (inputAnticipo) {
    inputAnticipo.addEventListener('input', recalcularTodo);
  }
  if (selectTipoIva) {
    selectTipoIva.addEventListener('change', recalcularTodo);
  }

  recalcularTodo();
})();
