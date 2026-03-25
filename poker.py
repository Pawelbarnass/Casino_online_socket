import secrets
import os
import random
import treys as treys
import requests

class Player:
    #Represents player instance
    
    #classs attributes:
    #sid - sid from socket connection
    #username - from login
    #balance - from database
    #bet - current bet
    #hand - player's hand

    def __init__(self, username, sid, balance=1000):
        self.username = username
        self.balance = balance
        self.ready = False
        self.current_bet = 0
        self.sid = sid
        self.state = ''
        self.hand = []
        self.elegible_pots = []

    #Class methods:

    #recieves a card filename from the deck
    def recieve_card(self, card):
        self.hand.append(card)

    #used to manage player's bets
    def bet(self, amount):
        if amount > self.balance:
            raise ValueError("Insufficient balance to place this bet.")
        self.current_bet += amount
        self.balance -= amount
        print(f"Player: {self.username}, Bet:{amount}, balance: {self.balance}, current_bet:{self.current_bet}")

    #Resets bet and hand for new round
    def reset(self):
        self.current_bet = 0
        self.hand = []
        self.ready = False
        self.elegible_pots.clear()
        pass

    def get_state(self):
        return {
            'sid': self.sid,
            'username': self.username,
            'efbalance': self.balance,
            'hand': [card for card in self.hand],
        }

class Dealer:
    #Contains and manages the card deck and deals cards
    
    #Attributes:
    #card_deck - the deck

    def __init__(self):
        self.card_deck = [ filename for filename in os.listdir("./static/cards/cardFronts")]
        self.shuffle()

    #Methods:

    def reset_deck(self):
        self.card_deck = [ filename for filename in os.listdir("./static/cards/cardFronts")]
    
    #Returns card filename popped from card stack
    def deal(self):
        return self.card_deck.pop()
    
    #shuffles the deck
    def shuffle(self):
        if len(self.card_deck) != 52:
            self.reset_deck()
        # Get a random integer from random.org to use as a seed
        try:
            response = requests.get(
                "https://www.random.org/integers/",
                params={
                    "num": 1,
                    "min": 0,
                    "max": 999999999,
                    "col": 1,
                    "base": 10,
                    "format": "plain",
                    "rnd": "new"
                },
                timeout=4
            )
            response.raise_for_status()
            random_seed = int(response.text.strip())
            rng = random.Random(random_seed)
            rng.shuffle(self.card_deck)
            print(f"Deck shuffled with random.org seed: {random_seed}")
        except Exception as e:
            # Fallback to system random if API fails
            print(f"Random.org failed ({e}), using system random.")
            secrets.SystemRandom().shuffle(self.card_deck)
        print("Deck shuffled.")
    
        


class Room:
    #Class manages poker table by assigning players to seats and removing when they leave
    #Class manages the game of poker in poker room by returning round_state and player_state
    #for every round phase, which are sent via sockets to present the game area to players
    #the game_state contains community cards, pot values, players tokens to be displayed on page
    #the player_state contains individual player info such as their hand

    #class attributes:
    #player_seating - maps player instance to their seat (1-5)
    #betting_order - contains player instances in betting order
    #round_order - [pre fold, fold, turn, river, showdown] : contains every round phase in order
    #current_round_phase - contains current round phase; used in next_round_phase
    #dealer_position - a virtual dealer seat used to determine sb and bb players
    #pots - contains pots for round and their values
    #room_id - contains unique id from sockets
    #dealer - dealer instance for the room
    #community cards - cards revealed in each round
    #default small blind - value
    #default big blind - value

    def __init__(self, room_id):
        self.player_seating = {1: None, 2: None, 3: None, 4: None, 5: None,}
        self.current_round_phase = None
        self.round_order = ['pre-flop', 'flop', 'turn', 'river', 'showdown']
        self.dealer_position = None
        self.betting_order = None
        self.pots = {}
        self.room_id = room_id
        self.dealer = Dealer()
        self.community_cards = []
        self.round_active = False
        self.DEFAULT_SMALL_BLIND = 10
        self.DEFAULT_BIG_BLIND = 20
        self.player_ranks = {}
        self.betts_going = False

    #Class methods

    #Adds a player instance to seating map
    def add_player(self, player):
        if self.round_active:
            raise SystemError("Cannot join a room while round is ongoing")
        
        for seat, p in self.player_seating.items():
            if p is not None and p.username == player.username:
                raise ValueError("This player already exists in the room.")

        if self.player_count() > 5:
            raise ValueError("Room is full, cannot add more players.")
        
        if player.balance <= 0:
            raise ValueError("You have insufficent funds to play!")
        
        for seat, values in self.player_seating.items():
            if self.player_seating[seat] is None:
                self.player_seating[seat] = player
                break
        return self.get_player_seating()

    #Removes a player instance from seating map
    def remove_player(self, player):
        if player not in self.player_seating.values():
            raise KeyError("Player does not exist in the room.")
        
        print(f"Removing player {player.username} from room {self.room_id}.")
        for seat, p in self.player_seating.items():
            if p == player:
                self.player_seating[seat] = None
                break
        return self.get_player_seating()

    def initiate_dealer_pos(self):
        seatpicks = []
        for seat, player in self.player_seating.items():
            if player is not None:
                seatpicks.append(seat)
                
        self.dealer_pos = random.choice(seatpicks)
    
    #sets up a new round and sets first round phase, returns the round state before betting
    def initiate_round(self):
        self.round_reset()
        self.round_active = True
        self.community_cards = []
        self.current_round_phase = self.round_order[0]
        self.dealer.shuffle()

        for player in self.player_seating.values():
            if player is not None:
                player.reset()
                player.state = 'playing'
                player.recieve_card(self.dealer.deal())
                player.recieve_card(self.dealer.deal())
        return self.get_round_state()
    
    #moves to the next phase in poker round
    #returns round state before betting
    def next_round_phase(self):
        #This doesnt fully work, breaks ath end of round
        if self.current_round_phase is not None:
            self.current_round_phase = self.round_order[self.round_order.index(self.current_round_phase) + 1]
        else:
            return None

        if self.current_round_phase =='flop':
             # Burn a card
            self.dealer.deal()
            # Deal the flop
            self.community_cards.extend([self.dealer.deal() for _ in range(3)])
        elif self.current_round_phase =='turn':
            # Burn a card
            self.dealer.deal()
            # Deal the turn
            self.community_cards.append(self.dealer.deal())
        elif self.current_round_phase =='river':
            # Burn a card
            self.dealer.deal()
            # Deal the river
            self.community_cards.append(self.dealer.deal())
        elif self.current_round_phase =='showdown':
            self.tally_winnings()
            self.round_reset()
            return None
        return self.get_round_state()
     

    #figures out betting order for betting round
    #returns the game state after betting
    def initiate_betting(self):
        self.betting_order = []

        if self.current_round_phase == 'pre-flop':
            if self.player_count() < 2:
                raise ValueError("Need at least two players to start a hand.")

            # Get seated positions in order
            seated_positions = [i for i in range(1,len(self.player_seating)+1) if self.player_seating[i] is not None]
            print(f"Seats: {seated_positions}")

            # Find SB and BB
            sb_pos = ((self.dealer_pos) % len(seated_positions))
            bb_pos = ((self.dealer_pos + 1) % len(seated_positions))

            sb_player = self.player_seating[seated_positions[sb_pos]]
            bb_player = self.player_seating[seated_positions[bb_pos]]

            print(f"SB: {sb_player.username}, BB: {bb_player.username}")
            sb_player.bet(self.DEFAULT_SMALL_BLIND)
            bb_player.bet(self.DEFAULT_BIG_BLIND)
            self.pots[len(self.pots)] += self.DEFAULT_BIG_BLIND + self.DEFAULT_SMALL_BLIND

            for seat, player in self.player_seating.items():
                if player == bb_player:
                    for i in range(seat, seat + len(self.player_seating)):
                        if self.player_seating[i % len(self.player_seating) + 1] is not None:
                            self.betting_order.append(self.player_seating[i % len(self.player_seating) + 1])
                    break
        else:
            for i in range(self.dealer_pos, self.dealer_pos + len(self.player_seating)):
                if self.player_seating[i % len(self.player_seating) + 1] is not None:
                    self.betting_order.append(self.player_seating[i % len(self.player_seating) + 1])
        
        print(f"Betting order for: {self.current_round_phase} -> {[player.username for player in self.betting_order if player is not None]}")
        return self.get_round_state()

    #Returns a handle to next player in betting order or None if round ends
    #Used to notify players about decsions
    def get_next_player(self):
        if self.betts_going and self.betting_order:
            available_actions = []
            available_actions.append('call')
            available_actions.append('fold')
            next = self.betting_order.pop(0)
            print(f'Next: {type(next)}, actions: {type(available_actions)}')

            return [next, available_actions]

        elif self.betting_order and not self.betts_going:
            next = self.betting_order.pop(0)
            max_bet = 0
            available_actions = []

            if next.state == 'folded':
                if not self.betting_order:
                    return [None, None]
                return [ next, available_actions ]
            elif next.state == 'all-in':
                if not self.betting_order:
                    return [None, None]
                return [ next, available_actions ]
            
            if next.balance == 0:
                raise ValueError("You have insufficient funds to play!")
            
            for pla in self.player_seating.values():
                if pla is not None and pla.current_bet > max_bet:
                    max_bet = pla.current_bet

            if max_bet > next.current_bet:
                available_actions.append('call')
            elif max_bet == next.current_bet:
                available_actions.append('check')
            if max_bet - next.current_bet < next.balance:
                available_actions.append('raise')
            available_actions.append("fold")
            available_actions.append("all-in")
            return [ next, available_actions ]
        else:
            print('Extending betting round')
            max_bet = 0
            self.betting_order.clear()
            for pla in self.player_seating.values():
                if pla is not None and pla.state != 'folded':
                    if pla.current_bet > max_bet:
                        max_bet = pla.current_bet

            for pla in self.player_seating.values():
                if pla is not None:
                    if pla.current_bet < max_bet and pla.state != 'folded':
                        self.betts_going = True
                        self.betting_order.append(pla)

            if self.betts_going and self.betting_order:
                print(f'Recursion started, betting order: {self.betting_order}')
                return self.get_next_player()
            
            self.betts_going = False
            return [ None, None]

    #Handles player actions - call, raise, fold, check; for a player instance
    def handle_player_action(self, player, action, amount=0):
        if action is None:
            return None
        max_bet = 0
        msg = ''
        for pla in self.player_seating.values():
            if pla is not None:
                if pla.current_bet > max_bet:
                    max_bet = pla.current_bet

        if player.state != 'all-in':
            player.elegible_pots.append(len(self.pots))
        

        try:
            if action == 'call':
                if max_bet == 0 or player.state == 'all-in':
                    raise ValueError("Cannot call")
                msg = f"{player.username} calls {max_bet}."
                self.pots[len(self.pots)] += max_bet - player.current_bet
                player.bet(max_bet - player.current_bet)
            elif action == 'raise':
                if max_bet == 0:
                    raise ValueError("Cannot raise to 0")
                msg = f"{player.username} raises by {amount}."
                self.pots[len(self.pots)] += max_bet + amount - player.current_bet
                player.bet(max_bet + amount - player.current_bet)
            elif action == 'fold':
                player.state = 'folded'
                msg = f"{player.username} folds."
            elif action == 'check':
                if max_bet  != player.current_bet:
                    raise ValueError("Can't check, there's a bet to match.")
                msg = f"{player.username} checks."
            elif action == 'bet':
                if max_bet > 0:
                    raise ValueError("There is already a bet")
                self.pots[len(self.pots)] += amount
                player.bet(amount)
            elif action == 'all-in':
                all_bet = player.balance
                player.bet(all_bet)
                player.state = 'all-in'
                self.pots[len(self.pots)] += all_bet
            else:
                print("WTF?")
            
            print(f"Pot value: {self.pots[1]}")
            return msg
        except ValueError as e:
            raise e
        except Exception as e:
            print(f"Server Error when processing player action: {e}")
            raise e
    
    def tally_winnings(self):
        print(f"Pots: {self.pots}")
        for nr in self.pots.keys():
            player_list = []
            for player in self.player_seating.values():
                if player is not None and nr in player.elegible_pots:
                    player_list.append(player)

            winners = self.calculate_winner(player_list)
            tied = len(winners)
            print(f"Winners: {winners}")
            for winner in winners:
                    winner.balance += self.pots[nr]/tied
                    print(f"Player {winner.username} won! -in his pot")
            
    #Helpers:

    def get_player_ranks(self):
        if self.player_ranks:
            return self.player_ranks

    #Returns a player with best hand from a list
    def calculate_winner(self, player_list):
        best_players = []
        lowest_score = None
        board = []
        for card in self.community_cards:
            board.append(self.map_card_to_treys(card))

        for player in player_list:
            if player is not None and player.state != 'folded':
                hand= [self.map_card_to_treys(player.hand[0]), self.map_card_to_treys(player.hand[1])]
                Eval = treys.Evaluator()
                score = Eval.evaluate(hand, board)
                rank_class = Eval.get_rank_class(score)
                class_name = Eval.class_to_string(rank_class)
                self.player_ranks[player] = class_name
                if lowest_score is None or score == lowest_score:
                    best_players.append(player)
                if lowest_score is None or score < lowest_score:
                    best_players.clear()
                    lowest_score = score
                    best_players.append(player)

        return best_players

    def get_round_state(self):
        pot_sum = 0
        for pot in self.pots.values():
            pot_sum += pot

        return{
            'pot': pot_sum,
            'round_phase': self.current_round_phase,
            'round_active': self.round_active,
            'community_cards': [card for card in self.community_cards],
            'bets': {
                seat: player.current_bet
                for seat, player in self.player_seating.items()
                if player is not None
            },
            'balances': {
                seat: player.balance
                for seat, player in self.player_seating.items()
                if player is not None
            }
        }
    
    def get_player_seating(self):
        return {
        seat: player.username
        for seat, player in self.player_seating.items()
        if player is not None
    }

    def player_count(self):
        count = 0
        for pla in self.player_seating.values():
            if pla is not None:
                count += 1
        return count

    def round_reset(self):
        self.round_active = False
        self.pots.clear()
        self.pots[1] = 0
        self.community_cards.clear()
        self.current_round_phase = None
    
    def map_card_to_treys(self, card):
        card = card[0:-4]
        RANK_MAP = {
        '2': '2', '3': '3', '4': '4', '5': '5',
        '6': '6', '7': '7', '8': '8', '9': '9',
        '10': 'T', 'jack': 'J', 'queen': 'Q', 'king': 'K', 'ace': 'A'
        }

        SUIT_MAP = {
        'clubs': 'c',
        'diamonds': 'd',
        'hearts': 'h',
        'spades': 's'
        }

        parts = card.lower().split('_of_')
        rank = RANK_MAP[parts[0]]
        suit = SUIT_MAP[parts[1]]
        card_str = rank+ suit
        trey_card = treys.Card.new(card_str)
        return trey_card