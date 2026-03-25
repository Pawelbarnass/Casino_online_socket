from flask_socketio import SocketIO, join_room, leave_room, emit
from flask import request
from eventlet import sleep
from models import db,User
from poker import Room, Player

# Główna instancja SocketIO będzie przekazywana z app.py
socketio = SocketIO(path='/ws')

# Słownik przechowujący pokoje gier, gdzie kluczem jest identyfikator pokoju
gamerooms = {}
current_player = None
available_actions = None

# --- WebSocket Events ---
@socketio.on('join')
def on_join(data):
    username = data['username']
    room = data['room']
    user_sid = request.sid
    join_room(room)
    if room not in gamerooms:
       gamerooms[room] = Room(room)
    try:
        tokens = User.query.filter_by(username=username).one().tokens
        seating = gamerooms[room].add_player(Player(username=username, sid=user_sid, balance=tokens))
        emit('status', {'msg': f"{username} has entered the room."}, room=room)
        emit('seating_update', seating, room=room)
    except Exception as e:
        print(f"Server Error adding player {username} to game: {e}")
        emit('error_message', {'msg': f"Failed to join game. Please try again. Reason: {e}"}, room=user_sid)
        return

@socketio.on('leave')
def on_leave(data, player = None):
    print("on_leave event received on server:", data)
    username = data['username']
    room = data['room']
    user_sid = request.sid
    if player is None:
        for pla in gamerooms[room].player_seating.values():
            if  (pla is not None) and (pla.sid == user_sid):
                player = pla
    try:
        seating = gamerooms[room].remove_player(player)
        leave_room(room)
        emit('status', {'msg': f"{username} has left the room."}, room=room)
        emit('seating_update', seating, room=room)
    except KeyError:
        print(f"Player {username} not found in game {room}.")
        emit('error', {'msg': 'Failed to leave game. Player not found.'}, room=user_sid)
        return
    if gamerooms[room].player_count() < 2:
        emit('status', {'msg': 'Not enough players to continue the game.'}, room=room)
        
    if gamerooms[room].player_count() == 0:
        gamerooms.pop(room, None)
    
    emit('seating_update', seating, room=room)

@socketio.on('disconnect')
def on_disconnect(data):
    print(f"Player disconnected: {data}")
    user_sid = request.sid

    for room, game in gamerooms.items():
        for player in game.player_seating.values():
            if (player is not None) and (player.sid == user_sid):
                username = player.username
                print("Client disconnected: " + username + " SID: " + user_sid)
                on_leave({'username': username, 'room': room}, player)
                return

@socketio.on('text_message')
def on_text_message(data):
    print("on_text_message event received on server:", data)
    room = data.get('room')
    message = data.get('message')
    username = data.get('username')
    if room in gamerooms:
        print(f"Chat message in room {room} from {username}: {message}")
        emit('new_message', {'username': username, 'msg': message}, room=room)
    else:
        print(f"Room '{room}' not found in gamerooms.")

# --- Game Events ---
@socketio.on('player-ready')
def on_player_ready(data):
    room_id = data.get('room')
    username = data.get('username')
    game = gamerooms.get(room_id)
    global current_player
    global available_actions

    if not game:
        print(f"Room {room_id} not found.")
        return

    player = None
    for p in game.player_seating.values():
        if p and p.username == username:
            player = p
            break
    if player is not None and player.balance <= 0 and (player.state != 'folded' or player.state != 'all-in'):
        emit('error_message', {'msg': f"You have insifficient funds to play"}, room=player.sid)
        seating = gamerooms[room_id].remove_player(player)
        emit('seating_update', seating, room=room_id)


    if player:
        player.ready = True
        print(f"Player {username} is ready.")

    # Notify players of the change in ready status
    ready_count = sum(1 for p in game.player_seating.values() if p and p.ready)
    total_players = game.player_count()
    emit('status', {'msg': f"{ready_count}/{total_players} players are ready."}, room=room_id)

    # Check if the game can start
    if total_players > 1 and ready_count == total_players:
        print(f"All {total_players} players are ready. Starting game in room {room_id}.")
        emit('status', {'msg': "All players are ready. Starting the game..."}, room=room_id)
        
        game.initiate_dealer_pos()
        game.initiate_round()
        update_players(room_id)

        game_state = game.get_round_state()
        game_state['players'] = {seat: p.get_state() for seat, p in game.player_seating.items() if p}
        emit('game_update', game_state, room=room_id)

        game.initiate_betting()
        emit('status', {'msg': '--- PRE-FLOP ---'}, room=room_id)

        game_state = game.get_round_state()
        game_state['players'] = {seat: p.get_state() for seat, p in game.player_seating.items() if p}
        emit('game_update', game_state, room=room_id) # Send updated bets
        update_players(room_id) # Send updated balances

        [current_player, available_actions ] = game.get_next_player()
        if current_player:
            active_player_seat = None
            for seat, player in game.player_seating.items():
                if player == current_player:
                    active_player_seat = seat
                    break
            game_state = game.get_round_state()
            game_state['active_player_seat'] = active_player_seat
            emit('game_update', game_state, room=room_id)
            emit('your_turn', {'available_actions': available_actions}, room=current_player.sid)
            emit('status', {'msg': f"It's {current_player.username}'s turn."}, room=room_id)

@socketio.on('player_action')
def on_player_action(data):
    room = data['room']
    username = data['username']
    game = gamerooms.get(room)
    player = None
    global current_player
    global available_actions
    for pla in game.player_seating.values():
        if pla and pla.username == username:
            player = pla
            break
    if player != current_player:
        print(f"Not expecting player {player.username} to turn")
        return
    if not player:
        print(f"Error: Player {username} not found in room {room}")
        return

    action = data['action']
    amount = data.get('amount')

    try:
        message = game.handle_player_action(player, action, amount)
        if message:
            print(message)
            emit('status', {'msg': message}, room=room)

        update_players(room)
        game_state = game.get_round_state()
        emit('game_update', game_state, room=room)
    except ValueError as e:
        emit('your_turn', {'available_actions': available_actions}, room=current_player.sid)
        emit('error_message', {'msg': str(e)}, room=player.sid)
        return
    except Exception as e:
        print(f"Server error: {e}")

   
    [ current_player, available_actions ] = game.get_next_player()
    if current_player is not None:
        active_player_seat = None
        for seat, player in game.player_seating.items():
            if player == current_player:
                active_player_seat = seat
                break
        game_state = game.get_round_state()
        game_state['active_player_seat'] = active_player_seat
        update_players(room)
        emit('game_update', game_state, room=room)
        emit('your_turn', {'available_actions': available_actions}, room=current_player.sid)
        emit('status', {'msg': f"It's {current_player.username}'s turn."}, room=room)

        if current_player.state == 'all-in' or current_player.state == 'folded':
            data = {'room': room, 'username': current_player.username, 'action': None}
            on_player_action(data)

    if current_player is None:
        gamestate = game.next_round_phase()
        if gamestate:
            print(f"New round phase: {gamestate['round_phase']}")
            new_phase = game.current_round_phase
            emit('status', {'msg': f'--- {new_phase} ---'}, room=room)
            emit('game_update', gamestate, room=room)
            update_players(room)

            game.initiate_betting()
            [ current_player, available_actions ] = game.get_next_player()
            if current_player:
                emit('your_turn', {'available_actions': available_actions}, room=current_player.sid)
                emit('status', {'msg': f"It's {current_player.username}'s turn."}, room=room)
                update_players(room)
                if current_player.state == 'all-in' or current_player.state == 'folded':
                    data = {'room': room, 'username': current_player.username, 'action': None}
                    on_player_action(data)
        else:
            #Round has ended
            socketio.start_background_task(emit_ranks_delayed, room)
            for player in gamerooms[room].player_seating.values():
                if player is not None:
                    user = User.query.filter_by(username=player.username).first()
                    if user:
                        user.tokens = player.balance
            db.session.commit()
            update_players(room)
            for player in gamerooms[room].player_seating.values():
                if player is not None:
                    player.reset()


# Dodaj tu także funkcje pomocnicze, np. emit_game_update, advance_turn, advance_game_phase

def update_players(room):
    for player in gamerooms[room].player_seating.values():
        if player is not None:
            emit('player_update', player.get_state(), room=player.sid)
    return

def emit_ranks_delayed(room):
    ranks = gamerooms[room].get_player_ranks()
    socketio.emit('status', {'msg': "Round Over"}, room=room)
    for player, rank in ranks.items():
        sleep(1.5)
        message = f"{player.username} has {rank}"
        socketio.emit('status', {'msg': message}, room=room)
    gamerooms[room].round_reset()
    gamestate = gamerooms[room].get_round_state()
    print(f"Gamestate: {gamestate}")
    socketio.emit('game_update', gamestate, room=room)
    
