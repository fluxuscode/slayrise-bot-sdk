[English](../en/games.md) | [Русский](../ru/games.md) | **Português (Brasil)**

# Jogos e diálogos

## Como organizar uma partida

Instale o SDK pelo [guia rápido](quickstart.md). Cada exemplo funciona como um bot separado. Execute um processo por bot com o token e o ID da sala de sempre. Os jogadores podem usar o cliente atual.

```bash
python examples/party_games.py
```

- Abra as inscrições com `!fashion`, `!dance` ou `!mafia`. Quem inicia já participa. Os outros têm 20 segundos para enviar `!join`. O dono da sala pode usar `!stopgame`.
- No desfile, 2–8 pessoas têm 90 segundos para se vestir e oito segundos cada na passarela. Sussurre `!vote @name` ao bot em 20 segundos. São necessários dois votos válidos e um único líder. O bot não consulta o guarda-roupa.
- A batalha de dança tem 2–8 participantes e três rodadas de dez segundos. Repita o gesto. Só vale a primeira tentativa por rodada. Em caso de empate, os líderes que acertaram pelo menos uma vez dividem a vitória.
- Máfia exige 4–8 jogadores. O bot distribui os papéis por sussurro. Durante o dia, todos têm 30 segundos para votar em segredo. À noite, só a máfia tem 15 segundos para escolher. A cidade vence se eliminar a máfia. A máfia vence se chegar à dupla final por votação. A saída de um jogador remove os votos relacionados. Uma partida sem decisão termina sem prêmio.
- Veja as missões com `!quests` e a classificação com `!top`. Os pontos pertencem ao bot e não afetam a carteira do jogo.

## Como criar um jogo

`bot.sessions.dialog(user, handler)` inicia uma tarefa independente como em `examples/quiz.py`. Use `await dialog.answer(timeout=30)` para obter o próximo sussurro do jogador sem comando. A fila aceita quatro respostas. Cada pessoa tem um diálogo, com limite padrão de 64 no total. Sair cancela o diálogo. `bot.sessions.play(game, handler)` reserva uma partida na sala. Ambos retornam `False` quando ocupados. Os prazos padrão são de 120 e 600 segundos. A reconexão cancela os cenários ativos.

`Game.join` aceita participantes na inscrição. `Game.begin` muda a fase e limpa os votos. `Game.vote` rejeita votos duplicados, em si mesmo e de pessoas de fora. `Game.leaders` retorna todos os líderes. O bot determina os períodos de votação, a participação e os prêmios.

Registre `bot.zones.add` antes de conectar, como em `examples/treasure.py`. Ajuste as coordenadas do farol e do baú na sala e envie `!hunt`. As zonas usam o destino XZ do movimento, inclusive em 3D. O destino não comprova a chegada. Sentar ou sair remove a presença. A lista inicial não dispara ações. A assinatura de movimentos é automática. Use funções curtas e evite consultas periódicas.

`Progress` salva missões e classificação em um arquivo SQLite local. Use um arquivo persistente por sala e bot. Chame `record` uma vez para o grupo com um ID de evento único. Repetir esse ID não concede pontos extras. Mantenha os nomes das missões estáveis. `profile` retorna pontos, contadores e conquistas. `top` mostra os líderes. Faça cópias de segurança. O registro cresce com os prêmios distribuídos.
