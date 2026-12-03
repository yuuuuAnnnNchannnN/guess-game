import socket
import threading
import queue
import json
from itertools import count
from room import Room
from question_bank import load_questions

HOST = '0.0.0.0'
PORT = 6666


class Player:
    def __init__(self, conn, player_id):
        self.conn = conn
        self.id = player_id
        self.room = None
        self.outbox = queue.Queue(maxsize=256)

    def send(self, kind, **data):
        try:
            self.outbox.put_nowait({'type': kind, **data})
        except queue.Full:
            events.put(('disconnect', self, None))

    def writer(self):
        try:
            while True:
                data = self.outbox.get()
                if data is None:
                    break
                self.conn.sendall((json.dumps(data, ensure_ascii=False)+'\n').encode('utf-8'))
        except OSError:
            events.put(('disconnect', self, None))

    def reader(self):
        try:
            with self.conn.makefile('rb') as f:
                while True:
                    line = f.readline(65537)
                    if not line or len(line) > 65536 or not line.endswith(b'\n'):
                        break
                    try:
                        data = json.loads(line)
                        if isinstance(data, dict):
                            events.put(('message', self, data))
                    except (ValueError, UnicodeError):
                        self.send('ERROR', message='JSON 格式錯誤')
        except OSError:
            pass
        finally:
            events.put(('disconnect', self, None))


events = queue.Queue()
players = {}
rooms = {}
player_ids = count(1)
room_ids = count(1)


def accept_loop(server):
    while True:
        try:
            conn, addr = server.accept()
        except OSError:
            break
        p = Player(conn, next(player_ids))
        events.put(('connect', p, None))


def leave_room(p, disconnected=False):
    room = p.room
    if room is None:
        return
    room.players.remove(p)
    p.room = None
    room.reset()
    if not disconnected:
        p.send('LOBBY', message='已返回大廳')
    if room.players:
        room.broadcast('NOTICE', message='另一位玩家已離開，對局取消，等待新玩家。')
        room.update()
    else:
        del rooms[room.id]
        print(f'房間 {room.id} 已刪除')


def join_room(p, room):
    room.players.append(p)
    p.room = room
    p.send('JOINED', room_id=room.id)
    room.update()
    if len(room.players) == 2:
        room.start()


def handle(p, data, questions):
    kind = data.get('type')
    if kind == 'ROOM_LIST':
        p.send('ROOM_LIST', rooms=[{'id': r.id, 'count': len(r.players), 'state': r.state} for r in rooms.values()])
    elif kind in ('CREATE_ROOM', 'JOIN_ROOM'):
        if p.room is not None:
            p.send('ERROR', message='請先離開目前房間')
            return
        if kind == 'CREATE_ROOM':
            rid = f'{next(room_ids):03d}'
            rooms[rid] = Room(rid, questions)
            join_room(p, rooms[rid])
        else:
            rid = data.get('room_id')
            room = rooms.get(rid) if isinstance(rid, str) else None
            if room is None or len(room.players) >= 2:
                p.send('ERROR', message='房間不存在或已滿')
            else:
                join_room(p, room)
    elif kind == 'LEAVE_ROOM':
        leave_room(p)
    elif kind in ('DESCRIBE', 'GUESS') and p.room is not None:
        p.room.action(p, data)
    else:
        p.send('ERROR', message='目前無法執行此操作')


def disconnect(p):
    if players.pop(p.id, None) is None:
        return
    leave_room(p, True)
    try:
        p.conn.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
    p.conn.close()
    try:
        p.outbox.put_nowait(None)
    except queue.Full:
        pass
    print(f'Player {p.id} 已離線')


def main():
    questions = load_questions()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind((HOST, PORT))
        server.listen(32)
        print('===== 你說我猜 V2.0 Server =====')
        print(f'Port {PORT}，題庫 {len(questions)} 題，等待連線...')
        threading.Thread(target=accept_loop, args=(server,), daemon=True).start()
        try:
            while True:
                # 所有房間狀態只由主執行緒修改，避免競爭問題。
                try:
                    kind, p, data = events.get(timeout=0.1)
                    if kind == 'connect':
                        players[p.id] = p
                        p.send('WELCOME', player=p.id)
                        threading.Thread(target=p.writer, daemon=True).start()
                        threading.Thread(target=p.reader, daemon=True).start()
                        print(f'Player {p.id} 已連線')
                    elif kind == 'disconnect':
                        disconnect(p)
                    elif p.id in players:
                        handle(p, data, questions)
                except queue.Empty:
                    pass
                for room in list(rooms.values()):
                    room.tick()
        except KeyboardInterrupt:
            print('Server 關閉')
        finally:
            for p in list(players.values()):
                disconnect(p)


if __name__ == '__main__':
    main()
