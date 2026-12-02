// Cuenta regresiva de las páginas 403 y 404. El destino es el enlace fijo de
// la plantilla; nunca sale de la dirección visitada. Sin JavaScript no hay
// redirección y el enlace sigue funcionando.
(function () {
  'use strict';

  var aviso = document.getElementById('redireccion');
  var enlace = document.getElementById('volver');
  if (!aviso || !enlace) {
    return;
  }
  var contador = aviso.querySelector('[data-segundos]');
  var cancelar = aviso.querySelector('button');
  var estado = document.getElementById('redireccion-estado');
  var segundos = Number(contador.textContent);
  var reloj = null;

  function detener() {
    if (reloj === null) {
      return;
    }
    window.clearInterval(reloj);
    reloj = null;
    aviso.hidden = true;
    estado.textContent = 'Redirección cancelada.';
    enlace.focus();
  }

  aviso.hidden = false;
  reloj = window.setInterval(function () {
    segundos -= 1;
    contador.textContent = String(segundos);
    if (segundos <= 0) {
      window.clearInterval(reloj);
      reloj = null;
      window.location.assign(enlace.href);
    }
  }, 1000);

  cancelar.addEventListener('click', detener);
  document.addEventListener('keydown', function (evento) {
    if (evento.key === 'Escape') {
      detener();
    }
  });
}());
