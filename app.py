# =============================================================================
# app.py — Generador de Material Didáctico Musical
# Desarrollado con Streamlit + music21 + ReportLab
# =============================================================================

import streamlit as st
import music21
from music21 import converter, stream, note, chord, harmony
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle, Paragraph,
    Spacer, Image as RLImage, HRFlowable
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT
import tempfile
import os
import io
from PIL import Image as PILImage

# =============================================================================
# CONFIGURACIÓN DE LA PÁGINA STREAMLIT
# =============================================================================
st.set_page_config(
    page_title="Generador de Material Musical",
    page_icon="🎵",
    layout="wide"
)

st.title("🎵 Generador de Material Didáctico Musical")
st.markdown("Sube tu partitura en MusicXML y genera automáticamente fichas pedagógicas en PDF.")

# =============================================================================
# SECCIÓN 1 — INGESTA DE DATOS (uploads de archivos)
# =============================================================================
st.header("1. Sube tus archivos")

col1, col2, col3 = st.columns(3)

with col1:
    st.subheader("📄 Partitura")
    musicxml_file = st.file_uploader(
        "Archivo MusicXML",
        type=["xml", "musicxml"],
        help="Exporta desde MuseScore, Sibelius o Finale en formato MusicXML"
    )

with col2:
    st.subheader("🏫 Logo del Colegio")
    logo_colegio = st.file_uploader(
        "Logo colegio (PNG/JPG)",
        type=["png", "jpg", "jpeg"]
    )

with col3:
    st.subheader("👨‍🏫 Logo / Firma Profesor")
    logo_profesor = st.file_uploader(
        "Logo profesor (PNG/JPG)",
        type=["png", "jpg", "jpeg"]
    )

# =============================================================================
# SECCIÓN 2 — LÓGICA DE DIAGRAMAS (función "mock"/simulada)
# =============================================================================

def get_diagramas_mock(nombre_nota: str) -> dict:
    """
    Función mock que simula un diccionario de diagramas por instrumento.
    
    En producción, aquí retornarías rutas reales a imágenes SVG/PNG
    con los diagramas de digitación para cada instrumento.
    
    Parámetros:
        nombre_nota (str): Nombre de la nota en formato "Do4", "Re4", etc.
    
    Retorna:
        dict: Diccionario con texto simulado para cada instrumento.
    """
    # Mapeo de nombres en notación latina a anglosajona para el nombre de archivo
    mapa_notas = {
        "C": "Do", "D": "Re", "E": "Mi", "F": "Fa",
        "G": "Sol", "A": "La", "B": "Si"
    }
    
    # Extraemos solo la letra (sin octava) para construir el nombre del archivo
    # nombre_nota puede venir como "C4", "D#4", etc. desde music21
    letra = nombre_nota[0].upper()
    nombre_latín = mapa_notas.get(letra, letra)
    
    # Simulación: en producción, estas serían rutas a archivos SVG reales
    return {
        "Flauta": f"[Diagrama_Flauta_{nombre_latín}.svg]",
        "Bajo":   f"[Diagrama_Bajo_{nombre_latín}.svg]",
        "Piano":  f"[Diagrama_Piano_{nombre_latín}.svg]",
    }

# =============================================================================
# SECCIÓN 3 — PROCESAMIENTO MUSICAL con music21
# =============================================================================

def procesar_musicxml(archivo_bytes: bytes) -> dict:
    """
    Lee el archivo MusicXML con music21 y extrae:
      - Título de la obra
      - Compositor
      - Lista de notas únicas (sin repetición) con octava
      - Lista de acordes detectados
    
    Parámetros:
        archivo_bytes (bytes): Contenido del archivo MusicXML.
    
    Retorna:
        dict con claves: titulo, compositor, notas, acordes
    """
    # Guardamos el archivo en un temp file porque music21 trabaja con rutas
    with tempfile.NamedTemporaryFile(suffix=".xml", delete=False) as tmp:
        tmp.write(archivo_bytes)
        tmp_path = tmp.name

    try:
        # Parseamos la partitura completa
        partitura = converter.parse(tmp_path)

        # --- Extracción de metadatos ---
        titulo = "Sin título"
        compositor = "Desconocido"
        if partitura.metadata:
            if partitura.metadata.title:
                titulo = partitura.metadata.title
            if partitura.metadata.composer:
                compositor = partitura.metadata.composer

        # --- Extracción de notas y acordes ---
        notas_encontradas = []      # Lista de objetos note.Note
        acordes_encontrados = []    # Lista de objetos chord.Chord
        notas_unicas = set()        # Para evitar duplicados en la ficha

        # Aplanamos toda la partitura en una sola secuencia de elementos
        elementos = partitura.flat.notesAndRests

        for elemento in elementos:
            if isinstance(elemento, note.Note):
                # Guardamos la nota con su octava (ej: "C4", "G#3")
                notas_encontradas.append(elemento)
                notas_unicas.add(elemento.nameWithOctave)

            elif isinstance(elemento, chord.Chord):
                # Para acordes, tomamos la nota más aguda como representativa
                acordes_encontrados.append(elemento)
                # También registramos todas las notas del acorde
                for n in elemento.notes:
                    notas_unicas.add(n.nameWithOctave)

        # Ordenamos las notas únicas por pitch (altura) de grave a agudo
        notas_ordenadas = sorted(
            notas_unicas,
            key=lambda n: music21.pitch.Pitch(n).midi
        )

        return {
            "titulo": titulo,
            "compositor": compositor,
            "notas": notas_ordenadas,          # Lista de strings: ["C3","D4",...]
            "acordes": acordes_encontrados,     # Objetos chord.Chord
            "total_notas": len(notas_encontradas),
            "total_acordes": len(acordes_encontrados),
        }

    finally:
        # Siempre limpiamos el archivo temporal
        os.unlink(tmp_path)

# =============================================================================
# SECCIÓN 4 — GENERACIÓN DEL PDF con ReportLab
# =============================================================================

def guardar_imagen_temporal(uploaded_file) -> str | None:
    """
    Guarda un archivo subido por Streamlit en disco temporal.
    Retorna la ruta del archivo temporal, o None si no hay archivo.
    """
    if uploaded_file is None:
        return None
    
    sufijo = os.path.splitext(uploaded_file.name)[1]  # .png, .jpg, etc.
    with tempfile.NamedTemporaryFile(suffix=sufijo, delete=False) as tmp:
        tmp.write(uploaded_file.getvalue())
        return tmp.name

def generar_pdf(datos: dict, path_logo_colegio: str | None,
                path_logo_profesor: str | None) -> bytes:
    """
    Genera el PDF en memoria usando ReportLab y retorna los bytes.
    
    Estructura del PDF:
      1. Encabezado con logos
      2. Línea divisoria
      3. Título y compositor
      4. Resumen estadístico
      5. Tabla de notas con espacios para diagramas
    """
    buffer = io.BytesIO()

    # Márgenes del documento A4
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=1.5 * cm,
        leftMargin=1.5 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.5 * cm,
    )

    # Estilos base
    estilos = getSampleStyleSheet()
    estilo_titulo = ParagraphStyle(
        "Titulo", parent=estilos["Title"],
        fontSize=18, textColor=colors.HexColor("#1a1a2e"),
        spaceAfter=4
    )
    estilo_subtitulo = ParagraphStyle(
        "Subtitulo", parent=estilos["Normal"],
        fontSize=11, textColor=colors.HexColor("#555555"),
        spaceAfter=12, alignment=TA_CENTER
    )
    estilo_celda = ParagraphStyle(
        "Celda", parent=estilos["Normal"],
        fontSize=9, alignment=TA_CENTER
    )
    estilo_nota = ParagraphStyle(
        "Nota", parent=estilos["Normal"],
        fontSize=10, alignment=TA_CENTER,
        textColor=colors.HexColor("#1a1a2e")
    )

    elementos_pdf = []  # Lista de flowables para ReportLab

    # -------------------------------------------------------------------------
    # ENCABEZADO: Logo colegio | espacio | Logo profesor
    # -------------------------------------------------------------------------
    ALTO_LOGO = 2.0 * cm   # Altura máxima de los logos en el PDF

    def logo_flowable(path: str | None, ancho_max=4 * cm) -> RLImage | Paragraph:
        """Crea un flowable de imagen o un placeholder si no hay logo."""
        if path:
            try:
                img = RLImage(path, width=ancho_max, height=ALTO_LOGO,
                              kind="proportional")
                return img
            except Exception:
                pass
        # Placeholder de texto si no se subió imagen
        return Paragraph("<i>[Sin logo]</i>",
                         ParagraphStyle("P", fontSize=8,
                                        textColor=colors.grey,
                                        alignment=TA_CENTER))

    tabla_header = Table(
        [[logo_flowable(path_logo_colegio),
          Paragraph("", estilos["Normal"]),
          logo_flowable(path_logo_profesor)]],
        colWidths=["30%", "40%", "30%"]
    )
    tabla_header.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN",  (0, 0), (0, 0),  "LEFT"),
        ("ALIGN",  (2, 0), (2, 0),  "RIGHT"),
    ]))
    elementos_pdf.append(tabla_header)
    elementos_pdf.append(Spacer(1, 0.3 * cm))
    elementos_pdf.append(HRFlowable(width="100%", thickness=1.5,
                                     color=colors.HexColor("#3a86ff")))
    elementos_pdf.append(Spacer(1, 0.4 * cm))

    # -------------------------------------------------------------------------
    # TÍTULO Y COMPOSITOR
    # -------------------------------------------------------------------------
    elementos_pdf.append(
        Paragraph(f"🎵 {datos['titulo']}", estilo_titulo)
    )
    elementos_pdf.append(
        Paragraph(f"Compositor: {datos['compositor']}", estilo_subtitulo)
    )

    # Resumen estadístico breve
    elementos_pdf.append(
        Paragraph(
            f"Notas totales: <b>{datos['total_notas']}</b> &nbsp;&nbsp;|&nbsp;&nbsp; "
            f"Acordes detectados: <b>{datos['total_acordes']}</b> &nbsp;&nbsp;|&nbsp;&nbsp; "
            f"Notas únicas: <b>{len(datos['notas'])}</b>",
            ParagraphStyle("Stats", parent=estilos["Normal"],
                           fontSize=9, alignment=TA_CENTER,
                           textColor=colors.HexColor("#555555"),
                           spaceAfter=14)
        )
    )

    # -------------------------------------------------------------------------
    # TABLA DE NOTAS Y DIAGRAMAS
    # -------------------------------------------------------------------------
    # Cabecera de la tabla
    cabecera = [
        Paragraph("<b>#</b>",      estilo_celda),
        Paragraph("<b>Nota</b>",   estilo_celda),
        Paragraph("<b>🎷 Flauta</b>", estilo_celda),
        Paragraph("<b>🎸 Bajo</b>",   estilo_celda),
        Paragraph("<b>🎹 Piano</b>",  estilo_celda),
    ]

    filas = [cabecera]

    # Altura de cada fila de diagrama (espacio para futuras imágenes)
    ALTO_FILA = 2.2 * cm

    for idx, nota_str in enumerate(datos["notas"], start=1):
        diagramas = get_diagramas_mock(nota_str)

        fila = [
            Paragraph(str(idx), estilo_celda),
            Paragraph(f"<b>{nota_str}</b>", estilo_nota),
            Paragraph(diagramas["Flauta"], estilo_celda),
            Paragraph(diagramas["Bajo"],   estilo_celda),
            Paragraph(diagramas["Piano"],  estilo_celda),
        ]
        filas.append(fila)

    # Anchos de columna: #, Nota, Flauta, Bajo, Piano
    anchos = [1.0 * cm, 2.0 * cm, 5.0 * cm, 5.0 * cm, 5.0 * cm]

    tabla_notas = Table(filas, colWidths=anchos, rowHeights=None)
    tabla_notas.setStyle(TableStyle([
        # Cabecera
        ("BACKGROUND",   (0, 0), (-1, 0), colors.HexColor("#3a86ff")),
        ("TEXTCOLOR",    (0, 0), (-1, 0), colors.white),
        ("FONTSIZE",     (0, 0), (-1, 0), 10),
        ("BOTTOMPADDING",(0, 0), (-1, 0), 8),
        ("TOPPADDING",   (0, 0), (-1, 0), 8),
        # Filas alternas
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.HexColor("#f0f4ff"), colors.white]),
        # Bordes
        ("GRID",         (0, 0), (-1, -1), 0.5, colors.HexColor("#cccccc")),
        ("BOX",          (0, 0), (-1, -1), 1.0, colors.HexColor("#3a86ff")),
        # Alineación general
        ("VALIGN",       (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN",        (0, 0), (-1, -1), "CENTER"),
        # Altura mínima de filas de datos
        ("ROWHEIGHT",    (0, 1), (-1, -1), ALTO_FILA),
    ]))

    elementos_pdf.append(tabla_notas)
    elementos_pdf.append(Spacer(1, 0.5 * cm))

    # Nota al pie
    elementos_pdf.append(
        Paragraph(
            "* Los diagramas de digitación se agregarán en versiones posteriores.",
            ParagraphStyle("Pie", parent=estilos["Normal"],
                           fontSize=7, textColor=colors.grey,
                           alignment=TA_LEFT)
        )
    )

    # Construimos el PDF y retornamos los bytes
    doc.build(elementos_pdf)
    return buffer.getvalue()

# =============================================================================
# SECCIÓN 5 — BOTÓN DE PROCESO Y EXPORTACIÓN
# =============================================================================
st.divider()
st.header("2. Generar Material Didáctico")

if st.button("🚀 Procesar y Generar PDF", type="primary",
             disabled=(musicxml_file is None)):

    if musicxml_file is None:
        st.error("⚠️ Por favor sube un archivo MusicXML antes de continuar.")
    else:
        with st.spinner("🎼 Procesando partitura con music21..."):
            try:
                datos = procesar_musicxml(musicxml_file.getvalue())

                st.success(f"✅ Partitura cargada: **{datos['titulo']}** "
                           f"— {datos['total_notas']} notas, "
                           f"{len(datos['notas'])} únicas, "
                           f"{datos['total_acordes']} acordes.")

                # Vista previa de notas extraídas
                with st.expander("🔍 Ver notas únicas extraídas"):
                    st.write(datos["notas"])

            except Exception as e:
                st.error(f"❌ Error al procesar el MusicXML: {e}")
                st.stop()

        with st.spinner("📄 Generando PDF con ReportLab..."):
            try:
                # Guardamos logos en disco temporal para ReportLab
                path_colegio  = guardar_imagen_temporal(logo_colegio)
                path_profesor = guardar_imagen_temporal(logo_profesor)

                pdf_bytes = generar_pdf(datos, path_colegio, path_profesor)

                # Limpiamos archivos temporales de logos
                for p in [path_colegio, path_profesor]:
                    if p and os.path.exists(p):
                        os.unlink(p)

                st.success("✅ PDF generado correctamente.")

            except Exception as e:
                st.error(f"❌ Error al generar el PDF: {e}")
                st.stop()

        # -------------------------------------------------------------------------
        # BOTÓN DE DESCARGA
        # -------------------------------------------------------------------------
        nombre_archivo = f"material_{datos['titulo'].replace(' ', '_')}.pdf"

        st.download_button(
            label="⬇️ Descargar PDF",
            data=pdf_bytes,
            file_name=nombre_archivo,
            mime="application/pdf",
            type="primary"
        )

elif musicxml_file is None:
    st.info("👆 Sube un archivo MusicXML para habilitar la generación del PDF.")