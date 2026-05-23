from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
import models
from database import engine, get_db

models.Base.metadata.create_all(bind=engine)

app = FastAPI(title="SMAT Persistente")

class EstacionCreate(BaseModel):
    id: int
    nombre: str
    ubicacion: str

class LecturaCreate(BaseModel):
    estacion_id: int
    valor: float

@app.post("/estaciones/", status_code=201)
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

@app.post("/lecturas/", status_code=201)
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

@app.get("/estaciones/{id}/historial")
def obtener_historial(id: int, db: Session = Depends(get_db)):  # ← agregamos db
    # PASO 1: Verificar si la estación existe en la DB
    estacion = db.query(models.EstacionDB).filter(
        models.EstacionDB.id == id
    ).first()
    if not estacion:
        raise HTTPException(status_code=404, detail="Estación no registrada")

    # PASO 2: Filtrar lecturas desde la DB
    lecturas_filtradas = [
        l.valor for l in db.query(models.LecturaDB).filter(
            models.LecturaDB.estacion_id == id
        ).all()
    ]

    # PASO 3: Calcular promedio evitando división entre cero
    if len(lecturas_filtradas) > 0:
        promedio = sum(lecturas_filtradas) / len(lecturas_filtradas)
    else:
        promedio = 0.0

    # PASO 4: Retornar JSON
    return {
        "estacion_id": id,
        "lecturas": lecturas_filtradas,
        "conteo": len(lecturas_filtradas),
        "promedio": round(promedio, 2)
    }