# Wyzeo

Wyzeo is a flight price tracker which uses flight-search APIs compare new flight prices with historical prices and notifies the user when a flight increases, decreases, or reaches a target price set by the client. 


# Importante

Esta es la versión que tengo el domingo 13 de diciembre a las 23:55 (deadline de la entrega). Sin embargo, continue trabajando en ella durante la noche, y la versión final, incluyendo la memoria finalizada, se puede encontrar en el próximo repositorio de GitHub:

(https://github.com/valentin-rod/wyzeo)

Lo comento por si cabe la posibilidad de que se evalue esa versión del proyecto, o que por lo menos se valore al asignar la nota.

Muchas gracias

# Como empezar el bot

Paso 1: Comenzar el chat con el bot con el enlace t.me/wyzeo_bot y /start

Paso 2: Introducir /track ORIGIN DEST DEPART [RETURN] [TARGET] [CURRENCY]
Donde:
ORIGIN -> Código de 3 letras del aeropuerto de origen asignado por IATA
DEST -> Código de 3 letras del aeropuerto de destino asignado por IATA
DEPART -> Fecha de ida en formato isoformat 'YYYY-MM-DD'
[RETURN] -> Fecha de vuela en formato isoformat 'YYYY-MM-DD'
[TARGET] -> Precio objetivo al cual el bot notifica que ha llegado a dicho precio
[CURRENCY] -> Moneda en la cual mostrar los precios