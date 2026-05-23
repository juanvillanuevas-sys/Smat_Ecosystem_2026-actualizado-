from fastapi import FastAPI, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
import models
from database import engine, get_db

models.Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="SMAT - Sistema de Monitoreo de Alerta Temprana",
    description="""
API robusta para la gestión y monitoreo de desastres naturales.
Permite la telemetría de sensores en tiempo real y el cálculo de niveles de riesgo.
**Entidades principales:**
* **Estaciones:** Puntos de monitoreo físico.
* **Lecturas:** Datos capturados por sensores.
* **Riesgos:** Análisis de criticidad basado en umbrales.
""",
    version="1.0.0",
    terms_of_service="http://unmsm.edu.pe/terms/",
    contact={
        "name": "Soporte Técnico SMAT - FISI",
        "url": "http://fisi.unmsm.edu.pe",
        "email": "desarrollo.smat@unmsm.edu.pe",
    },
    license_info={
        "name": "Apache 2.0",
        "url": "https://www.apache.org/licenses/LICENSE-2.0.html",
    },
)


class EstacionCreate(BaseModel):
    id: int
    nombre: str
    ubicacion: str

class LecturaCreate(BaseModel):
    estacion_id: int
    valor: float


# ──────────────────────────────────────────────
# ENDPOINTS PREVIOS (sin cambios en lógica)
# ──────────────────────────────────────────────

@app.post(
    "/estaciones/",
    status_code=201,
    tags=["Gestión de Infraestructura"],
    summary="Registrar una nueva estación de monitoreo",
    description="Inserta una estación física (ej. río, volcán, zona sísmica) en la base de datos relacional."
)
def crear_estacion(estacion: EstacionCreate, db: Session = Depends(get_db)):
    nueva_estacion = models.EstacionDB(
        id=estacion.id,
        nombre=estacion.nombre,
        ubicacion=estacion.ubicacion
    )
    db.add(nueva_estacion)
    db.commit()
    db.refresh(nueva_estacion)
    return {"msj": "Estación guardada en DB", "data": nueva_estacion}


@app.post(
    "/lecturas/",
    status_code=201,
    tags=["Telemetría de Sensores"],
    summary="Recibir datos de telemetría",
    description="Recibe el valor capturado por un sensor y lo vincula a una estación existente mediante su ID."
)
def registrar_lectura(lectura: LecturaCreate, db: Session = Depends(get_db)):
    estacion = db.query(models.EstacionDB).filter(
        models.EstacionDB.id == lectura.estacion_id
    ).first()
    if not estacion:
        raise HTTPException(status_code=404, detail="Estación no existe")

    nueva_lectura = models.LecturaDB(
        valor=lectura.valor,
        estacion_id=lectura.estacion_id
    )
    db.add(nueva_lectura)
    db.commit()
    return {"status": "Lectura guardada en DB"}


@app.get(
    "/estaciones/{id}/riesgo",
    tags=["Análisis de Riesgo"],
    summary="Evaluar nivel de peligro actual",
    description="Analiza la última lectura recibida de una estación y determina si el estado es NORMAL, ALERTA o PELIGRO.",
    responses={404: {"description": "Estación no encontrada o sin lecturas registradas"}}
)
def obtener_riesgo(id: int, db: Session = Depends(get_db)):
    estacion = db.query(models.EstacionDB).filter(
        models.EstacionDB.id == id
    ).first()
    if not estacion:
        raise HTTPException(status_code=404, detail="Estación no registrada")

    ultima_lectura = db.query(models.LecturaDB).filter(
        models.LecturaDB.estacion_id == id
    ).order_by(models.LecturaDB.id.desc()).first()

    if not ultima_lectura:
        raise HTTPException(status_code=404, detail="La estación no tiene lecturas registradas")

    valor = ultima_lectura.valor
    if valor < 50:
        nivel = "NORMAL"
    elif valor < 80:
        nivel = "ALERTA"
    else:
        nivel = "PELIGRO"

    return {
        "estacion_id": id,
        "ultima_lectura": valor,
        "nivel_riesgo": nivel
    }


# ──────────────────────────────────────────────
# EV1: ENDPOINTS CON DOCUMENTACIÓN COMPLETA
# ──────────────────────────────────────────────

@app.get(
    "/estaciones/{id}/historial",
    tags=["Reportes Históricos"],
    summary="Consultar historial estadístico de una estación",
    description=(
        "Recupera todas las lecturas almacenadas para una estación específica "
        "e implementa dos cálculos estadísticos sobre la serie de datos:\n\n"
        "- **Conteo**: número total de lecturas registradas (len).\n"
        "- **Promedio**: media aritmética de todos los valores (sum / len). "
        "Si la estación no posee lecturas, el promedio retorna 0.0 para evitar "
        "una división entre cero."
    ),
    responses={404: {"description": "Estación no encontrada"}}
)
def obtener_historial(id: int, db: Session = Depends(get_db)):
    estacion = db.query(models.EstacionDB).filter(
        models.EstacionDB.id == id
    ).first()
    if not estacion:
        raise HTTPException(status_code=404, detail="Estación no registrada")

    lecturas_filtradas = [
        l.valor for l in db.query(models.LecturaDB).filter(
            models.LecturaDB.estacion_id == id
        ).all()
    ]

    promedio = sum(lecturas_filtradas) / len(lecturas_filtradas) if len(lecturas_filtradas) > 0 else 0.0

    return {
        "estacion_id": id,
        "lecturas": lecturas_filtradas,
        "conteo": len(lecturas_filtradas),
        "promedio": round(promedio, 2)
    }


@app.get(
    "/reportes/criticos",
    tags=["Auditoría"],
    summary="Listar lecturas que superan un umbral de alerta",
    description=(
        "Escanea la totalidad de lecturas almacenadas en la base de datos y "
        "filtra aquellas cuyo valor supere el parámetro opcional **umbral**.\n\n"
        "- Si **umbral** no se envía, se aplica el valor por defecto de **75.0**.\n"
        "- Si se envía (ej. `?umbral=90`), solo se retornan lecturas con valor > umbral.\n\n"
        "Este endpoint es útil para auditorías operativas y para identificar "
        "eventos anómalos en cualquier estación del sistema sin necesidad de "
        "consultar cada estación de forma individual."
    )
)
def reportes_criticos(
    umbral: Optional[float] = Query(default=75.0, description="Valor mínimo para considerar una lectura como crítica"),
    db: Session = Depends(get_db)
):
    lecturas_criticas = db.query(models.LecturaDB).filter(
        models.LecturaDB.valor > umbral
    ).all()

    return {
        "umbral_aplicado": umbral,
        "total_criticas": len(lecturas_criticas),
        "lecturas": [{"id": l.id, "estacion_id": l.estacion_id, "valor": l.valor} for l in lecturas_criticas]
    }


@app.get(
    "/estaciones/stats",
    tags=["Auditoría"],
    summary="Resumen ejecutivo del sistema SMAT",
    description=(
        "Genera un resumen ejecutivo del estado global del sistema de monitoreo. "
        "Consolida en una sola consulta los siguientes indicadores operativos:\n\n"
        "- **total_estaciones**: número de estaciones físicas registradas en la red.\n"
        "- **total_lecturas**: volumen acumulado de datos de telemetría recibidos.\n"
        "- **promedio_global**: media aritmética de todas las lecturas del sistema, "
        "independientemente de la estación de origen. Retorna 0.0 si no hay datos.\n\n"
        "Diseñado para paneles de control ejecutivos y monitoreo de cobertura de la red."
    )
)
def stats_globales(db: Session = Depends(get_db)):
    total_estaciones = db.query(models.EstacionDB).count()
    todas_las_lecturas = db.query(models.LecturaDB).all()

    total_lecturas = len(todas_las_lecturas)
    valores = [l.valor for l in todas_las_lecturas]
    promedio_global = round(sum(valores) / total_lecturas, 2) if total_lecturas > 0 else 0.0

    return {
        "total_estaciones": total_estaciones,
        "total_lecturas": total_lecturas,
        "promedio_global": promedio_global
    }