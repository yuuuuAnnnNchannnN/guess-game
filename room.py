import random
import time

DESCRIBE_TIME = 60
GUESS_TIME = 30
MAX_GUESSES = 5


class Room:
    def __init__(self, room_id, questions):
        self.id = room_id
        self.questions = questions
        self.players = []
        self.reset()

    def reset(self):
        self.state = 'WAITING'
        self.scores = {p.id: 0 for p in self.players}
        self.describer = None
        self.question = None
        self.round = 0
        self.attempts = 0
        self.deadline = 0
        self.used = []

    def broadcast(self, kind, **data):
        for p in self.players:
            p.send(kind, room_id=self.id, **data)

    def update(self):
        self.broadcast('ROOM_UPDATE', count=len(self.players), state=self.state)

    def start(self):
        self.reset()
        self.describer = random.choice(self.players)
        self.state = 'ROLE_ASSIGN'
        self.deadline = time.monotonic() + 3
        self.broadcast('ROLE_ASSIGN', player=self.describer.id)

    def next_round(self):
        available = [q for q in self.questions if q['answer'] not in self.used]
        if not available:
            self.used.clear()
            available = self.questions
        self.question = random.choice(available)
        self.used.append(self.question['answer'])
        self.round += 1
        self.attempts = 0
        self.state = 'DESCRIBER'
        self.deadline = time.monotonic() + DESCRIBE_TIME
        self.broadcast('GAME_STATE', state=self.state, player=self.describer.id,
                       time=DESCRIBE_TIME, round=self.round)
        self.describer.send('QUESTION', room_id=self.id, **self.question)

    def finish(self, message, points=0):
        self.state = 'ROUND_END'
        self.deadline = time.monotonic() + 5
        self.broadcast('ROUND_END', message=message, answer=self.question['answer'],
                       scores=self.scores.copy(), points=points, round=self.round)

    def tick(self):
        if len(self.players) != 2 or time.monotonic() < self.deadline:
            return
        if self.state == 'ROLE_ASSIGN':
            self.next_round()
        elif self.state == 'DESCRIBER':
            self.state = 'GUESSER'
            self.deadline = time.monotonic() + GUESS_TIME
            self.broadcast('GAME_STATE', state=self.state, player=self.describer.id,
                           time=GUESS_TIME, round=self.round, remaining=MAX_GUESSES)
        elif self.state == 'GUESSER':
            self.finish('猜題時間結束！本回合 0 分。')
        elif self.state == 'ROUND_END':
            self.describer = next(p for p in self.players if p is not self.describer)
            self.next_round()

    def action(self, player, data):
        self.tick()
        kind = data.get('type')
        if data.get('round') != self.round or data.get('room_id') != self.id:
            player.send('ERROR', message='回合已變更，請重新輸入。')
            return
        if kind == 'DESCRIBE' and self.state == 'DESCRIBER' and player is self.describer:
            value = data.get('message')
            if not isinstance(value, str) or not value.strip():
                return
            value = value.strip()
            for word in [self.question['answer']] + self.question['forbidden']:
                if word.casefold() in value.casefold():
                    player.send('ERROR', message=f'包含禁止詞語「{word}」，請重新輸入！')
                    return
            self.broadcast('DESCRIPTION', player=player.id, message=value)
        elif kind == 'GUESS' and self.state == 'GUESSER' and player is not self.describer:
            value = data.get('answer')
            if not isinstance(value, str) or not value.strip():
                return
            self.attempts += 1
            if value.strip().casefold() == self.question['answer'].casefold():
                points = 12 - self.attempts * 2
                self.scores[player.id] += points
                self.finish(f'Player {player.id} 答對！第 {self.attempts} 次猜對，獲得 {points} 分。', points)
            elif self.attempts >= MAX_GUESSES:
                self.finish('猜題次數已用完！本回合 0 分。')
            else:
                player.send('ERROR', message=f'答案錯誤！剩餘 {MAX_GUESSES-self.attempts} 次。')
        else:
            player.send('ERROR', message='目前不是你的操作階段！')
