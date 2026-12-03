import socket
import threading
import json

SERVER_IP = '127.0.0.1'
SERVER_PORT = 6666


def main():
    conn = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    conn.connect((SERVER_IP, SERVER_PORT))
    state = {'player': None, 'room': None, 'phase': 'WAITING', 'describer': None, 'round': 0}
    lock = threading.Lock()
    stopped = threading.Event()

    def send(kind, **data):
        conn.sendall((json.dumps({'type': kind, **data}, ensure_ascii=False)+'\n').encode('utf-8'))

    def receive():
        try:
            with conn.makefile('rb') as f:
                for line in f:
                    d = json.loads(line)
                    kind = d['type']
                    with lock:
                        if kind == 'WELCOME':
                            state['player'] = d['player']
                            print(f"\n你是 Player {d['player']}。大廳指令：create、list、join 001、exit")
                        elif kind == 'JOINED':
                            state.update(room=d['room_id'], phase='WAITING', round=0)
                            print(f"\n已加入房間 {d['room_id']}，輸入 leave 返回大廳")
                        elif kind == 'LOBBY':
                            state.update(room=None, phase='WAITING', round=0)
                            print('\n已返回大廳：create、list、join 001')
                        elif kind == 'ROOM_LIST':
                            print('\n===== 房間列表 =====')
                            for r in d['rooms']:
                                print(f"房間 {r['id']}：{r['count']}/2 人，{r['state']}")
                            if not d['rooms']:
                                print('目前沒有房間')
                        elif kind == 'ROOM_UPDATE':
                            state['phase'] = d['state']
                            print(f"\n房間 {d['room_id']}：{d['count']}/2 人，{d['state']}")
                        elif kind == 'ROLE_ASSIGN':
                            state.update(phase='ROLE_ASSIGN', describer=d['player'])
                            role = '敘述者' if state['player'] == d['player'] else '猜題者'
                            print(f'\n隨機分配：你是{role}，3 秒後開始')
                        elif kind == 'GAME_STATE':
                            state.update(phase=d['state'], describer=d['player'], round=d['round'])
                            active = (state['player'] == d['player']) == (d['state'] == 'DESCRIBER')
                            phase = '敘述' if d['state'] == 'DESCRIBER' else '猜題'
                            print(f"\n第 {d['round']} 回合：{phase}階段，{d['time']} 秒。" + ('輪到你輸入！' if active else '請等待對方。'))
                        elif kind == 'QUESTION':
                            print(f"\n答案：{d['answer']}\n分類：{d['category']}\n難度：{d['difficulty']}\n禁止詞語：{', '.join(d['forbidden'])}")
                        elif kind == 'DESCRIPTION':
                            print(f"\nPlayer {d['player']}：{d['message']}")
                        elif kind == 'ROUND_END':
                            state['phase'] = 'ROUND_END'
                            print(f"\n{d['message']}\n正確答案：{d['answer']}")
                            for p, score in d['scores'].items():
                                print(f'Player {p} 總分：{score}')
                            print('5 秒後交換角色')
                        elif kind in ('ERROR', 'NOTICE'):
                            print('\n'+d['message'])
        except (OSError, ValueError):
            pass
        finally:
            stopped.set()
            print('\n連線已結束，按 Enter 離開。')

    threading.Thread(target=receive, daemon=True).start()
    try:
        while not stopped.is_set():
            with lock:
                before = state.copy()
            text = input('> ').strip()
            if stopped.is_set() or text.lower() == 'exit':
                break
            if not text:
                continue
            if text == 'create':
                send('CREATE_ROOM')
            elif text == 'list':
                send('ROOM_LIST')
            elif text.startswith('join '):
                send('JOIN_ROOM', room_id=text.split(maxsplit=1)[1].zfill(3))
            elif text == 'leave':
                send('LEAVE_ROOM')
            else:
                with lock:
                    now = state.copy()
                if any(before[k] != now[k] for k in ('room','phase','round','describer')):
                    print('遊戲狀態已變更，請重新輸入。')
                    continue
                if now['room'] and now['phase'] == 'DESCRIBER' and now['player'] == now['describer']:
                    send('DESCRIBE', room_id=now['room'], round=now['round'], message=text)
                elif now['room'] and now['phase'] == 'GUESSER' and now['player'] != now['describer']:
                    send('GUESS', room_id=now['room'], round=now['round'], answer=text)
                else:
                    print('目前不能發言。大廳指令：create、list、join 001；leave 返回大廳。')
    except (KeyboardInterrupt, EOFError, OSError):
        pass
    finally:
        stopped.set()
        try:
            conn.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        conn.close()


if __name__ == '__main__':
    main()
