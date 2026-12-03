"""Las celdas vacías de descuentos no descartan días trabajados."""
import unittest

import pandas as pd

from payroll.data_processor import procesar_datos_excel


class DescuentosVaciosTests(unittest.TestCase):
    def test_vacios_y_espacios_equivalen_a_cero_sin_perder_montos(self):
        filas = pd.DataFrame([
            {"Empleado": "Ana", "Fecha": "2026-11-02", "Entrada": "09:00", "Salida": "17:00",
             "Descuento Inventario": None, "Descuento Caja": "", "Retiro": " "},
            {"Empleado": "Ana", "Fecha": "2026-11-03", "Entrada": "09:00", "Salida": "17:00",
             "Descuento Inventario": " ", "Descuento Caja": 500, "Retiro": 1000},
        ])
        resultado = procesar_datos_excel(filas, 14000, set())
        self.assertEqual(resultado["errores"], [])
        self.assertEqual(len(resultado["resultados"]), 2)
        primero, segundo = resultado["resultados"]
        self.assertEqual((primero["Descuento Inventario"], primero["Descuento Caja"], primero["Retiro"]), (0, 0, 0))
        self.assertEqual(primero["Sueldo Final"], 112000)
        self.assertEqual((segundo["Descuento Inventario"], segundo["Descuento Caja"], segundo["Retiro"]), (0, 500, 1000))
        self.assertEqual(segundo["Sueldo Final"], 110500)


if __name__ == "__main__":
    unittest.main()
