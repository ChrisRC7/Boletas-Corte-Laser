/* Portal de seguimiento de impresiones (LAIMI) — comportamiento de la página.
 *
 * Pide al servidor el estado de las boletas de un carné (POST /api/consulta)
 * y arma el resumen y una tarjeta por boleta. Los textos de los estados vienen
 * ya redactados del servidor (boletas/seguimiento.py); aquí solo se decide
 * cómo se ven. Todo dato se inserta con textContent, nunca como HTML.
 *
 * - "Recordar en este dispositivo" guarda el carné en localStorage.
 * - Una dirección como /#2024123456 consulta ese carné al abrirse.
 * - Con la página visible, el estado se vuelve a pedir cada
 *   `actualizar_cada` segundos (lo decide el servidor).
 */
'use strict';

(function () {
  var CLAVE_RECORDAR = 'laimi.carne';

  // Estado de la boleta -> aspecto de su tarjeta e insignia (ver estilos.css).
  var ASPECTO = {
    recibida: 'proceso', revision: 'proceso', revisada: 'proceso', en_cola: 'proceso',
    imprimiendo: 'activa', terminada: 'proceso',
    para_retirar: 'bien', entregada: 'neutra', cancelada: 'neutra'
  };
  var ICONO = { para_retirar: '✓', entregada: '✓', cancelada: '✕' };
  var FICHAS = [
    ['en_curso', 'En curso'],
    ['para_retirar', 'Listas para retirar'],
    ['entregadas', 'Entregadas'],
    ['canceladas', 'Canceladas']
  ];

  var carneActual = '';
  var temporizador = null;
  var intervalo = 0;
  var ultimaConsulta = 0;
  var consultando = false;

  // --- Utilidades -------------------------------------------------------------
  function $(id) { return document.getElementById(id); }

  function el(etiqueta, clase, texto) {
    var nodo = document.createElement(etiqueta);
    if (clase) nodo.className = clase;
    if (texto !== undefined && texto !== null) nodo.textContent = texto;
    return nodo;
  }

  function normalizar(texto) { return String(texto || '').replace(/[\s-]/g, ''); }
  function valido(carne) { return /^\d{6,12}$/.test(carne); }

  function guardado() {
    try { return localStorage.getItem(CLAVE_RECORDAR) || ''; } catch (e) { return ''; }
  }
  function recordar(carne) {
    try {
      if (carne) localStorage.setItem(CLAVE_RECORDAR, carne);
      else localStorage.removeItem(CLAVE_RECORDAR);
    } catch (e) { /* Navegación privada: no se puede recordar. */ }
  }

  // --- Avisos y estado de carga ----------------------------------------------
  function aviso(id, mensaje) {
    $(id).textContent = mensaje || '';
    $(id).hidden = !mensaje;
  }

  function ocupado(si) {
    var boton = $('consultar');
    boton.disabled = si;
    boton.textContent = si ? 'Consultando…' : 'Consultar';
    $('formulario').setAttribute('aria-busy', si ? 'true' : 'false');
  }

  // --- Servidor ------------------------------------------------------------------
  function pedir(carne) {
    return fetch('/api/consulta', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ carne: carne }),
      cache: 'no-store'
    }).catch(function () {
      throw new Error('No se pudo conectar con el servidor del laboratorio. Revise su conexión.');
    }).then(function (respuesta) {
      return respuesta.json().catch(function () { return null; }).then(function (datos) {
        if (!respuesta.ok || !datos) {
          throw new Error((datos && datos.error) || 'No se pudo hacer la consulta. Intente de nuevo.');
        }
        return datos;
      });
    });
  }

  function consultar(carne, silenciosa) {
    if (consultando) return;
    consultando = true;
    if (!silenciosa) ocupado(true);
    pedir(carne).then(function (datos) {
      var nuevo = datos.carne !== carneActual || $('resultado').hidden;
      carneActual = datos.carne;
      ultimaConsulta = Date.now();
      aviso('error', '');
      aviso('aviso-resultado', '');
      mostrar(datos, nuevo);
      programar(datos.actualizar_cada);
    }).catch(function (error) {
      // Si ya se ven datos (actualización automática), se conservan y se avisa arriba.
      aviso(silenciosa && !$('resultado').hidden ? 'aviso-resultado' : 'error', error.message);
    }).then(function () {
      consultando = false;
      if (!silenciosa) ocupado(false);
    });
  }

  // --- Actualización automática -------------------------------------------------
  function programar(segundos) {
    intervalo = Math.max(0, Number(segundos) || 0) * 1000;
    clearInterval(temporizador);
    temporizador = intervalo ? setInterval(refrescar, intervalo) : null;
  }

  function refrescar() {
    if (document.visibilityState === 'visible' && carneActual && !$('resultado').hidden) {
      consultar(carneActual, true);
    }
  }

  function textoActualizado() {
    var hora = new Date().toLocaleTimeString('es-CR', { hour: 'numeric', minute: '2-digit' });
    var texto = 'Actualizado a las ' + hora;
    var segundos = intervalo / 1000;
    if (segundos) {
      texto += segundos % 60 === 0
        ? ' · se actualiza cada ' + (segundos === 60 ? 'minuto' : (segundos / 60) + ' minutos')
        : ' · se actualiza cada ' + segundos + ' s';
    }
    return texto;
  }

  // --- Dibujo ----------------------------------------------------------------------
  function mostrar(datos, nuevo) {
    // Conservar los detalles abiertos al actualizar.
    var abiertas = {};
    Array.prototype.forEach.call(document.querySelectorAll('.boleta__mas[open]'), function (d) {
      abiertas[d.getAttribute('data-id')] = true;
    });

    $('consulta').hidden = true;
    $('resultado').hidden = false;
    $('carne-actual').textContent = datos.carne;

    var boletas = datos.boletas || [];
    var activas = boletas.filter(function (b) { return b.activa; });
    var terminadas = boletas.filter(function (b) { return !b.activa; });

    $('resumen').replaceChildren.apply($('resumen'), boletas.length ? fichas(datos.resumen) : []);
    $('vacio').hidden = boletas.length > 0;
    $('seccion-curso').hidden = !activas.length;
    $('seccion-historial').hidden = !terminadas.length;
    $('en-curso').replaceChildren.apply($('en-curso'), activas.map(function (b) { return tarjeta(b, abiertas); }));
    $('historial').replaceChildren.apply($('historial'), terminadas.map(function (b) { return tarjeta(b, abiertas); }));

    intervalo = Math.max(0, Number(datos.actualizar_cada) || 0) * 1000;
    $('actualizado').textContent = textoActualizado();
    if (nuevo) $('titulo-resultado').focus();
  }

  function fichas(resumen) {
    return FICHAS.map(function (par) {
      var valor = Number(resumen[par[0]]) || 0;
      var ficha = el('div', 'ficha' + (par[0] === 'para_retirar' && valor ? ' ficha--destacada' : ''));
      ficha.appendChild(el('span', 'ficha__valor', String(valor)));
      var etiqueta = el('span', 'ficha__etiqueta');
      if (par[0] === 'para_retirar' && valor) {
        var icono = el('span', null, '✓');
        icono.setAttribute('aria-hidden', 'true');
        etiqueta.appendChild(icono);
      }
      etiqueta.appendChild(document.createTextNode(par[1]));
      ficha.appendChild(etiqueta);
      return ficha;
    });
  }

  function insignia(boleta, aspecto) {
    var nodo = el('span', 'insignia insignia--' + aspecto);
    var marca = ICONO[boleta.estado] ? el('span', 'insignia__icono', ICONO[boleta.estado]) : el('span', 'insignia__punto');
    marca.setAttribute('aria-hidden', 'true');
    nodo.appendChild(marca);
    nodo.appendChild(document.createTextNode(boleta.titulo));
    return nodo;
  }

  function progreso(boleta) {
    var pasos = boleta.pasos || [];
    var actual = -1;
    pasos.forEach(function (p, i) { if (p.estado === 'actual') actual = i; });

    var texto;
    if (boleta.estado === 'cancelada') texto = 'Cancelada';
    else if (actual < 0) texto = 'Completada';
    else texto = 'Paso ' + (actual + 1) + ' de ' + pasos.length + ' · ' + pasos[actual].nombre;

    var barra = el('div', 'progreso__barra');
    barra.setAttribute('role', 'img');
    barra.setAttribute('aria-label', texto);
    pasos.forEach(function (p) { barra.appendChild(el('span', 'progreso__tramo progreso__tramo--' + p.estado)); });

    var pie = el('div', 'progreso__texto');
    pie.appendChild(el('span', 'progreso__paso', texto));
    if (boleta.recibida) pie.appendChild(el('span', null, 'Recibida el ' + boleta.recibida));

    var nodo = el('div', 'progreso');
    nodo.appendChild(barra);
    nodo.appendChild(pie);
    return nodo;
  }

  function lineaTiempo(pasos) {
    var lista = el('ol', 'linea-tiempo');
    lista.setAttribute('aria-label', 'Fases de la impresión');
    pasos.forEach(function (p) {
      var item = el('li', p.estado);
      var marca = el('span', 'marca', p.estado === 'hecho' ? '✓' : '');
      marca.setAttribute('aria-hidden', 'true');
      var nombre = el('span', 'nombre', p.nombre);
      var estado = { hecho: 'completada', actual: 'fase actual', pendiente: 'pendiente' }[p.estado] || '';
      var oculto = el('span', 'solo-lector', ' (' + estado + ')');
      nombre.appendChild(oculto);
      item.appendChild(marca);
      item.appendChild(nombre);
      item.appendChild(el('span', 'cuando', p.cuando || (p.estado === 'actual' ? 'Ahora' : '')));
      lista.appendChild(item);
    });
    return lista;
  }

  function datosPieza(detalles) {
    var lista = el('dl', 'datos');
    detalles.forEach(function (par) {
      lista.appendChild(el('dt', null, par[0]));
      lista.appendChild(el('dd', null, par[1]));
    });
    return lista;
  }

  function reimpresiones(lista) {
    var caja = el('div', 'reimpresiones');
    caja.appendChild(el('p', null, lista.length === 1
      ? 'Se volvió a imprimir 1 vez'
      : 'Se volvió a imprimir ' + lista.length + ' veces'));
    var ul = el('ul');
    lista.forEach(function (r) {
      var li = el('li');
      if (r.cuando) li.appendChild(el('span', 'cuando', r.cuando + ' — '));
      li.appendChild(document.createTextNode(r.motivo || 'Sin motivo indicado'));
      if (r.impresora) li.appendChild(document.createTextNode(' (impresora ' + r.impresora + ')'));
      ul.appendChild(li);
    });
    caja.appendChild(ul);
    return caja;
  }

  function tarjeta(boleta, abiertas) {
    var aspecto = ASPECTO[boleta.estado] || 'proceso';
    var nodo = el('article', 'boleta boleta--' + aspecto);

    var cabeza = el('div', 'boleta__cabeza');
    var titulo = el('div');
    titulo.appendChild(el('h3', 'boleta__numero', 'Boleta #' + boleta.id));
    if (boleta.archivo) titulo.appendChild(el('span', 'boleta__archivo', boleta.archivo));
    cabeza.appendChild(titulo);
    cabeza.appendChild(insignia(boleta, aspecto));
    nodo.appendChild(cabeza);

    nodo.appendChild(el('p', 'boleta__descripcion', boleta.descripcion));
    if (boleta.motivo_cancelacion) {
      var motivo = el('p', 'boleta__motivo');
      motivo.appendChild(el('strong', null, 'Motivo: '));
      motivo.appendChild(document.createTextNode(boleta.motivo_cancelacion));
      nodo.appendChild(motivo);
    }
    nodo.appendChild(progreso(boleta));

    var mas = el('details', 'boleta__mas');
    mas.setAttribute('data-id', String(boleta.id));
    mas.open = Boolean(abiertas[String(boleta.id)]);
    mas.appendChild(el('summary', null, 'Ver detalles'));
    mas.appendChild(lineaTiempo(boleta.pasos || []));
    if (boleta.detalles && boleta.detalles.length) mas.appendChild(datosPieza(boleta.detalles));
    if (boleta.reimpresiones && boleta.reimpresiones.length) mas.appendChild(reimpresiones(boleta.reimpresiones));
    nodo.appendChild(mas);
    return nodo;
  }

  // --- Eventos ------------------------------------------------------------------------
  function iniciar() {
    var campo = $('carne');

    campo.addEventListener('input', function () {
      var limpio = campo.value.replace(/[^\d\s-]/g, '');
      if (limpio !== campo.value) campo.value = limpio;
    });

    $('formulario').addEventListener('submit', function (evento) {
      evento.preventDefault();
      var carne = normalizar(campo.value);
      if (!valido(carne)) {
        aviso('error', 'Escriba un carné válido: solo números, sin letras.');
        campo.focus();
        return;
      }
      recordar($('recordar').checked ? carne : '');
      consultar(carne, false);
    });

    $('cambiar').addEventListener('click', function () {
      programar(0);
      carneActual = '';
      recordar('');                  // "Cambiar" también olvida el carné en este dispositivo.
      aviso('aviso-resultado', '');
      $('resultado').hidden = true;
      $('consulta').hidden = false;
      campo.value = '';
      campo.focus();
    });

    document.addEventListener('visibilitychange', function () {
      if (document.visibilityState === 'visible' && intervalo && Date.now() - ultimaConsulta >= intervalo) {
        refrescar();
      }
    });

    var enlace = '';
    try { enlace = normalizar(decodeURIComponent(location.hash.slice(1))); } catch (e) { /* #… mal formado */ }
    var recordado = guardado();
    $('recordar').checked = Boolean(recordado);
    var carne = valido(enlace) ? enlace : recordado;
    if (valido(carne)) {
      campo.value = carne;
      consultar(carne, false);
    }
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar);
  else iniciar();
})();
