# Wyzeo

Wyzeo is a Telegram flight price tracker which helps users keep tabs on fares for their indicated flight routes. It uses fast-flights to query Google Flight and parse the information.

# How to start the bot

Starting the bot is fairly simple. This step-by-step guide should enable you to start it on your own, although you might have some trouble with provider.py depending on your operating system (since I'm using macOS, my web crawler client imitates that OS system, I didn't test for other operating systems). Perhaps the solution is simply by modifying provider.py (line 186).

In any case, here is the step by step guide:

Step 0: If you don't want to create your own Telegram bot and access your stored data, you can skip to step 4.1, though it's likely I won't be running the program by then, so the bot will be offline

Step 1: Create a Telegram bot by messaging @BotFather '/newbot'

Step 2: One you've created your bot, create an .env file following .env.example and paste your Telegram bot's token

Step 3: Now, you should be able to run the code by running 'PYTHONPATH=src python -m wyzeo.main' in the terminal

Step 4: You should now able to talk to your bot on Telegram. Try running /help for a list of commands, and track your first flight by running '/track ORIGIN DEST DEPART [RETURN] [TARGET] [CURRENCY]' where:
            ORIGIN -> Código de 3 letras del aeropuerto de origen asignado por IATA
            DEST -> Código de 3 letras del aeropuerto de destino asignado por IATA
            DEPART -> Fecha de ida en formato isoformat 'YYYY-MM-DD'
            [RETURN] -> Fecha de vuela en formato isoformat 'YYYY-MM-DD'
            [TARGET] -> Precio objetivo al cual el bot notifica que ha llegado a dicho precio
            [CURRENCY] -> Moneda en la cual mostrar los precios

Step 4.1: If you skipped Steps 0-4, you can utilize my bot at t.me/wyzeo_bot, though as I said before, it's best if you create your own since mine will probably be offline. If by miracle it's online, you can go to Step 4.