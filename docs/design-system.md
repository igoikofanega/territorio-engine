---
name: Navarra foral
colors:
  # ── tinta · el armazón ──────────────────────────────────────────────────
  ink: '#16110f'
  ink-1: '#1c1614'
  ink-2: '#241d1a'
  ink-3: '#302722'
  line: '#352c27'
  text: '#f4efe8'
  text-2: '#a89e93'
  text-3: '#6b6058'
  # ── marca · la bandera ──────────────────────────────────────────────────
  carmin: '#a6132b'
  carmin-claro: '#c4182f'
  oro: '#c8952a'
  oro-claro: '#e5b455'
  esmeralda: '#1e7a55'
  esmeralda-claro: '#4e9c74'
  rojo-dato: '#cd6151'
  # ── papel · el mapa ─────────────────────────────────────────────────────
  papel: '#f5f1ea'
  papel-2: '#eae3d8'
  papel-line: '#d8cfc0'
  papel-text: '#221b18'
  sin-dato: '#dcd5c8'
typography:
  display-xl:
    fontFamily: Instrument Serif
    fontSize: 40px
    fontWeight: '400'
    lineHeight: 41px
  display-lg:
    fontFamily: Instrument Serif
    fontSize: 30px
    fontWeight: '400'
    lineHeight: 31px
  headline-lg:
    fontFamily: Archivo
    fontSize: 22px
    fontWeight: '700'
    lineHeight: 25px
    letterSpacing: -0.01em
  headline-sm:
    fontFamily: Archivo
    fontSize: 14px
    fontWeight: '600'
    lineHeight: 20px
  body-md:
    fontFamily: Archivo
    fontSize: 13px
    fontWeight: '400'
    lineHeight: 19px
  body-sm:
    fontFamily: Archivo
    fontSize: 12px
    fontWeight: '400'
    lineHeight: 17px
  label-caps:
    fontFamily: Geist Mono
    fontSize: 10px
    fontWeight: '500'
    lineHeight: 14px
    letterSpacing: 0.12em
  mono-data:
    fontFamily: Geist Mono
    fontSize: 24px
    fontWeight: '600'
    lineHeight: 29px
  mono-sm:
    fontFamily: Geist Mono
    fontSize: 13px
    fontWeight: '400'
    lineHeight: 18px
ramps:
  # Las cinco rampas del mapa. Valores canónicos en frontend/src/escalas.ts;
  # todas medidas contra el papel (#f5f1ea), no contra blanco.
  tierra: ['#4f1b00', '#6a2801', '#863605', '#9f481a', '#b65d31', '#ca744b', '#dc8c68']
  esmeralda: ['#013820', '#044c2e', '#00633b', '#19784d', '#348d60', '#51a176', '#6fb58d']
  divergente-5: ['#004d8f', '#448bcb', '#afaaa3', '#cd6151', '#831b16']
  divergente-6: ['#003968', '#226fb3', '#60aaf3', '#ef8070', '#ae4539', '#6f0000']
  semaforo: ['#1e7a55', '#c8952a', '#a6132b']
  categorica: ['#fc8680', '#804e03', '#979c35', '#006338', '#2ac1c8', '#0271b1', '#9b92e5', '#88427f']
rounded:
  sm: 0.4375rem
  DEFAULT: 0.5rem
  md: 0.75rem
  lg: 1rem
  full: 9999px
spacing:
  base: 4px
  xs: 4px
  sm: 8px
  md: 16px
  lg: 24px
  xl: 40px
  gutter: 20px
  margin-mobile: 16px
  margin-desktop: 32px
---

## Marca y carácter

Esto es un motor de datos sobre Navarra, y hasta ahora no lo decía. El sistema
anterior —«Sovereign Analytics», azul eléctrico `#0050cb`, Hanken Grotesk— era un
panel SaaS correcto y anónimo: podía haber sido de cualquier producto de cualquier
sector. El rediseño cambia eso por una identidad que viene de un sitio concreto:
la bandera de Navarra. Carmín del campo, oro de las cadenas, esmeralda del centro.

El tono no es corporativo sino editorial. Una interfaz de datos que se permite una
sola voz con carácter —el nombre del municipio en serif— y mantiene todo lo demás
disciplinado y denso.

## Color

El sistema tiene **tres superficies que no se pisan**, y ésa es la decisión de la
que cuelga todo lo demás:

- **Tinta** (`ink`…`ink-3`) — el armazón: barra superior, sidebar, ficha, tarjetas.
- **Papel** (`papel`) — el mapa, y sólo el mapa. Es la única superficie clara de la
  aplicación, deliberadamente. El mapa es el documento; el resto es el aparato que
  lo rodea.
- **Marca** (`carmin`, `oro`, `esmeralda`) — nunca como fondo de superficie: sólo
  acciones y estados.

### La regla del rojo

El carmín de la bandera choca con el rojo que ya significa «riesgo» en los datos.
Se resuelve por contexto, no renunciando a ninguno de los dos:

- **carmín saturado** (`#a6132b`) → sólo sobre tinta, sólo acciones;
- **rojo tierra desaturado** (`rojo-dato`, y los pasos cálidos de las rampas) →
  sólo sobre papel, sólo datos.

Como los contextos no se cruzan nunca, «rojo» no es ambiguo en ningún punto de la
interfaz. El corolario está en la ficha: un delta negativo es un dato, no una
acción, así que va en `rojo-dato` aunque esté sobre tinta.

### Carmín es acción, oro es estado

Dos colores de marca, dos trabajos que no se solapan. El carmín rellena botones
primarios; el oro marca lo activo: capa seleccionada, pestaña actual, anillo de
foco, municipio elegido en el mapa. Antes ambas cosas eran el mismo azul, y la
interfaz no distinguía «esto puedes pulsarlo» de «esto está pulsado».

### Las rampas del mapa

De veinte rampas sueltas de ColorBrewer a cinco sistémicas. El coste de las veinte
no era estético: era que «oscuro» no significaba lo mismo en dos capas seguidas, y
el lector no podía transferir nada de una a la siguiente.

| Rampa | Trabajo | Capas |
|---|---|---|
| **Tierra** | magnitud, oscuro = más | población, envejecimiento, aire, alquiler, paro, aislamiento, días de sol, cuánta duda |
| **Esmeralda** | magnitud donde más es mejor | renta, índice, servicios, fibra, extranjeros |
| **Divergente** (azul ↔ carmín) | cambio con signo | predicción, futuro, cohorte, contra pronóstico, clima, frío, LISA, motor demográfico, inflexión |
| **Semáforo** | estado | riesgo de despoblación |
| **Categórica** | identidad sin orden | arquetipos |

Los umbrales de cada capa no cambiaron: son los mismos números, repintados.

### Lo que el color no puede hacer solo

Las cinco rampas están medidas con el validador de la skill `dataviz` **contra el
papel** (`#f5f1ea`), no contra blanco. Tres consecuencias que son restricciones de
diseño, no detalles de implementación:

1. **El extremo claro tiene que despegarse del papel.** Las rampas del mockup
   original daban 1,05:1 contra el fondo del mapa: la clase más baja del coropleta
   simplemente no existía. Ahora el suelo es 2:1 (tierra 2,33; esmeralda 2,15).

2. **La divergente no puede ser esmeralda ↔ carmín**, por mucho que sea la
   bandera. Medidos, esos dos polos caen a ΔE 4,7 en deuteranopia: «crece mucho» y
   «cae mucho» son el mismo color. El polo positivo se queda en azul. Es el mismo
   fallo que ya se corrigió una vez cambiando RdYlGn por RdBu, y la identidad no es
   razón suficiente para reintroducirlo.

3. **Ocho categorías en un mapa no se distinguen sólo por color, y no hay paleta
   que lo arregle.** En un coropleta cualquier municipio puede ser vecino de
   cualquier otro, así que importan *todos* los pares, no los adyacentes en la
   leyenda; con ocho colores el peor par cae a ΔE 4,6 en protanopia lo ordenes como
   lo ordenes. Sólo las tres primeras ranuras aguantan. Por eso toda capa
   categórica **nombra la categoría** en leyenda y tooltip, y las categorías más
   frecuentes ocupan las primeras ranuras. Lo mismo vale para el semáforo de
   riesgo: verde/rojo queda en ΔE 6,3, dentro de la banda que sólo es legal con
   icono y etiqueta.

### El rayado: lo que el modelo no sabe

En la capa de predicción, el color dice cuánto cambia el modelo que va a cambiar un
municipio. No puede decir además si el modelo se fía de ese número, y en Navarra no
se fía en 207 de 272: su banda cruza el cero. Eso va en una **trama diagonal encima
del color** —rayas del propio papel, que sobre el coropleta se leen como un hueco—
para que las dos cosas se vean a la vez: qué predice y que no distingue el signo.

Como cualquier codificación que no es color, la leyenda la nombra, y con su
recuento: una trama sin número es una advertencia sin tamaño.

## Tipografía

Tres familias, tres trabajos, sin solapamiento:

- **Instrument Serif** — display. Nombres de lugar y titulares. Es la única voz
  editorial de una interfaz de datos, y es un recurso de identidad: reservada,
  aparece poco y por eso pesa. Reserva: Georgia.
- **Archivo** — interfaz. Etiquetas, cuerpo, botones. Grotesca con más carácter que
  Inter y mejor color de página a 12-13 px, que es donde vive casi todo el texto.
- **Geist Mono** — datos. Cifras tabulares, códigos INE y los rótulos en
  versalitas (`label-caps`). Reserva: `ui-monospace`.

La regla operativa: si es un número, va en mono; si es un nombre de sitio, va en
serif; todo lo demás es Archivo.

## Retícula y espacio

Sidebar fija de 280 px, ficha de 440 px, mapa fluido entre las dos. Bajo el mapa,
y solo del ancho del mapa, la línea de tiempo: 64 px. Ritmo de 4 px: todo padding y
margen es múltiplo de 4.

La ficha es una **columna**, no una capa encima. Es la diferencia entre poder leer
la ficha de un municipio y poder verlo: pegada a la derecha y en `absolute`,
aparecía justo sobre el que se acababa de pulsar.

- **Escritorio (1440px+):** tres columnas de widgets en el resumen.
- **Tableta (768-1024px):** la sidebar colapsa; dos columnas.
- **Móvil (<768px):** una columna, márgenes de 16 px.
- **Por debajo de 900 px** no hay sitio para 280 + 440 y mapa: ahí, y solo ahí, la
  ficha vuelve a ser una capa encima del mapa.

## Relieve

Sobre tinta las sombras no se ven, así que el relieve no lo dan: lo da el **escalón
de superficie** (`ink` → `ink-1` → `ink-2`) más un filete de 1 px en `line`.

- **Nivel 0 (fondo):** `ink`.
- **Nivel 1 (paneles, tarjetas):** `ink-1` con filete `line`.
- **Nivel 2 (campos hundidos, inputs):** `ink-2`.
- **Hover:** `ink-3`.
- **Flotante de verdad** (modales, recomendador, y la ficha por debajo de 900 px):
  ahí sí sombra, para separar lo que se superpone de lo que está encajado. La ficha
  en columna no la lleva: está encajada, y le basta el filete.

Los controles del mapa son la excepción: flotan sobre papel, así que llevan papel
translúcido con desenfoque, no tinta. Abrir un agujero oscuro en mitad del mapa
rompería la única superficie que tiene que leerse como documento.

## Formas

- **Botones y campos:** radio de 7-8 px.
- **Paneles y tarjetas:** 11-16 px.
- **Chips:** píldora completa, para distinguirlos de lo pulsable.

## Componentes

### Botones
- **Primario:** carmín sólido, texto blanco. Sin degradado.
- **Fantasma:** sin fondo, filete `line`, texto `text-2`; en hover sube a `text`.

### Campos
- Fondo `ink-2`, filete `line`, radio 7 px.
- **Foco:** borde `oro` con halo de 3 px al 15 %. El foco es un estado, y los
  estados son oro.

### Fila de capa (sidebar)
- Activa: fondo oro al 13 %, barra de 2 px en oro a la izquierda, icono en oro.
- A la derecha, **cuatro marcas que son la cobertura real de la capa**. El alquiler
  cubre 81 de 272 municipios; esconderlo era el error del panel anterior.

### Tarjeta de dato
- Fondo `ink-2`, rótulo en `label-caps`, valor en `mono-data`.
- El delta lleva `esmeralda-claro` o `rojo-dato` (ver la regla del rojo), nunca el
  carmín de marca.

### Línea de tiempo
- Vive pegada al borde inferior del mapa, del ancho del mapa. El tiempo es el
  segundo eje del producto: en un `<select>` de la sidebar no se veía ni cuántos
  años hay ni cuáles tienen dato.
- Año activo en **oro** (es estado), y el botón de reproducir también, mientras dura.
- Un año que se ha visitado y no tenía una sola fila se **atenúa** y lo dice con
  palabras («sin publicar todavía»), pero sigue pulsable: el mapa es la única fuente
  de cobertura que hay.

### Leyenda
- Vive sobre el mapa, así que es **papel sobre papel**: fondo `#fffdfa`, filete
  `papel-line`, texto `papel-text`.
- En capas categóricas y en el semáforo, cada fila lleva su etiqueta. El color
  nunca va solo.

### Mapa
- Fondo `papel`. Filete entre municipios en `papel` a 0,6 px: con blanco, el trazo
  se leía como una clase clarísima más y no como el hueco entre polígonos.
- Municipio seleccionado: trazo `oro` a 2,6 px.
- Sin dato en la capa activa: `sin-dato`, un beige apagado. Ni blanco (se
  confundiría con el papel) ni gris frío (rompería la gama).
