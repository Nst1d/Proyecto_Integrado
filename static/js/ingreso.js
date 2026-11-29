// Comodidad del asistente de ingreso. El servidor valida y evita duplicados
// aunque este archivo no se ejecute.
(function () {
  'use strict';

  var resumen = document.getElementById('resumen-errores');
  if (resumen) {
    resumen.focus();
  }

  var formulario = document.querySelector('form.ingreso');
  if (!formulario) {
    return;
  }

  var enviando = false;
  formulario.addEventListener('submit', function (evento) {
    // No se desactivan los botones: se perdería la acción elegida.
    if (enviando) {
      evento.preventDefault();
      return;
    }
    enviando = true;
    formulario.setAttribute('aria-busy', 'true');
  });

  // Al volver con el navegador, el formulario queda disponible otra vez.
  window.addEventListener('pageshow', function () {
    enviando = false;
    formulario.removeAttribute('aria-busy');
  });
}());
