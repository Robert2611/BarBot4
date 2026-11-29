// The Pi <-> mainboard command table and the protocol part of the Bluetooth
// task. Kept apart from main.cpp so the native replay test
// (host/replay/) can run them against the protocol transcripts.
#include "ProtocolCommands.h"
#include "Arduino.h"
#include "Protocol.h"
#include "Shared.h"
#include "Configuration.h"
#include "BalanceBoard.h"
#include "LEDController.h"
#include "StateMachine.h"

// defined in main.cpp (or by the native replay)
extern StateMachine state_m;
extern BalanceBoard balance;
extern Protocol protocol;
extern LEDController LEDContr;

void updateProtocol()
{
	if (state_m.is_started())
	{
		//only listen to commands when startup is done
		if (!protocol.acceptsCommands())
			protocol.setAcceptsCommand(true);
	}
	else
	{
		Serial.print("Starting (");
		Serial.print(state_m.get_state());
		Serial.println(")");
	}
	//always update
	protocol.update();
	if (protocol.abortRequested())
	{
		state_m.request_abort();
	}
}

void addCommands()
{
	//test command that returns done after a defined time
	protocol.addDoCommand("Delay",
		[](int param_c, char **param_v, long *result)
		{
			if (param_c == 1)
			{
				long t = atoi(param_v[0]);
				if (t > 0 && t < 5000)
				{
					state_m.start_delay(t);
					return true;
				}
			}
			return false;
		},
		[](int *error_code, long *parameter)
		{
			if (state_m.get_state() > BarBotState_t::Error)
			{
				(*error_code) = state_m.get_state();
				(*parameter) = 0;
				state_m.reset_error();
				return CommandStatus_t::Error;
			}
			else if (state_m.get_state() == BarBotState_t::Idle)
				return CommandStatus_t::Done;
			else
				return CommandStatus_t::Running;
		}
	);
	protocol.addDoCommand("Draft",
		[](int param_c, char **param_v, long *result)
		{
			if (param_c == 2)
			{
				long i = atoi(param_v[0]);
				long w = atoi(param_v[1]);
				if (i >= 0 && i < DRAFT_PORTS_COUNT && w > 0 && w < 400)
				{
					state_m.start_draft(i, w);
					return true;
				}
			}
			return false;
		},
		[](int *error_code, long *parameter)
		{
			if (state_m.get_state() > BarBotState_t::Error)
			{
				(*error_code) = state_m.get_state();
				(*parameter) = state_m.get_last_draft_remaining_weight();
				state_m.reset_error();
				return CommandStatus_t::Error;
			}
			else if (state_m.get_state() == BarBotState_t::Idle)
				return CommandStatus_t::Done;
			else
				return CommandStatus_t::Running;
		}
	);
	protocol.addDoCommand("Crush",
		[](int param_c, char **param_v, long *result)
		{
			if (param_c == 1)
			{
				long w = atoi(param_v[0]);
				if (w > 0 && w < 400)
				{
					state_m.start_crushing(w);
					return true;
				}
			}
			return false;
		},
		[](int *error_code, long *parameter)
		{
			if (state_m.get_state() > BarBotState_t::Error)
			{
				(*error_code) = state_m.get_state();
				(*parameter) = state_m.get_last_draft_remaining_weight();
				state_m.reset_error();
				return CommandStatus_t::Error;
			}
			else if (state_m.get_state() == BarBotState_t::Idle)
				return CommandStatus_t::Done;
			else
				return CommandStatus_t::Running;
		}
	);
	protocol.addDoCommand("Sugar",
		[](int param_c, char **param_v, long *result)
		{
			if (param_c == 1)
			{
				long w = atoi(param_v[0]);
				if (w > 0 && w < 400)
				{
					state_m.start_dispensing_sugar(w);
					return true;
				}
			}
			return false;
		},
		[](int *error_code, long *parameter)
		{
			if (state_m.get_state() > BarBotState_t::Error)
			{
				(*error_code) = state_m.get_state();
				(*parameter) = state_m.get_last_draft_remaining_weight();
				state_m.reset_error();
				return CommandStatus_t::Error;
			}
			else if (state_m.get_state() == BarBotState_t::Idle)
				return CommandStatus_t::Done;
			else
				return CommandStatus_t::Running;
		}
	);
	protocol.addDoCommand("Mix",
		[](int param_c, char **param_v, long *result)
		{
			if (param_c == 1)
			{
				long d = atol(param_v[0]);
				if (d > 0)
				{
					state_m.start_mixing(min(d, 255l));
					return true;
				}
			}
			return false;
		},
		[](int *error_code, long *parameter)
		{
			if (state_m.get_state() > BarBotState_t::Error)
			{
				(*error_code) = state_m.get_state();
				(*parameter) = 0; //error code sensefull??
				state_m.reset_error();
				return CommandStatus_t::Error;
			}
			else if (state_m.get_state() == BarBotState_t::Idle)
				return CommandStatus_t::Done;
			else
				return CommandStatus_t::Running;
		}
	);
	protocol.addDoCommand("Clean",
		[](int param_c, char **param_v, long *result)
		{
			if (param_c == 2)
			{
				long index = atoi(param_v[0]);
				long time = atoi(param_v[1]);
				if (index >= 0 && index < DRAFT_PORTS_COUNT && time > 100 && time <= 10000)
				{
					state_m.start_clean(index, time);
					return true;
				}
			}
			return false;
		},
		[](int *error_code, long *parameter)
		{
			if (state_m.get_state() > BarBotState_t::Error)
			{
				(*error_code) = state_m.get_state();
				(*parameter) = 0; //error code sensefull??
				state_m.reset_error();
				return CommandStatus_t::Error;
			}
			else if (state_m.get_state() == BarBotState_t::Idle)
				return CommandStatus_t::Done;
			else
				return CommandStatus_t::Running;
		}
	);
	protocol.addDoCommand("Straw",
		[](int param_c, char **param_v, long *result)
		{
			if (param_c == 0)
			{
				state_m.start_dispense_straw();
				return true;
			}
			return false;
		},
		[](int *error_code, long *parameter)
		{
			if (state_m.get_state() > BarBotState_t::Error)
			{
				(*error_code) = state_m.get_state();
				(*parameter) = 0; //error code sensefull??
				state_m.reset_error();
				return CommandStatus_t::Error;
			}
			else if (state_m.get_state() == BarBotState_t::Idle)
				return CommandStatus_t::Done;
			else
				return CommandStatus_t::Running;
		}
	);
	protocol.addDoCommand("Home",
		[](int param_c, char **param_v, long *result)
		{
			if (state_m.get_state() == Idle)
			{
				state_m.start_homing();
				return true;
			}
			return false;
		},
		[](int *error_code, long *parameter)
		{
			if (state_m.get_state() > BarBotState_t::Error)
			{
				(*error_code) = state_m.get_state();
				(*parameter) = 0; //error code sensefull??
				state_m.reset_error();
				return CommandStatus_t::Error;
			}
			else if (state_m.get_state() == BarBotState_t::Idle)
				return CommandStatus_t::Done;
			else
				return CommandStatus_t::Running;
		}
	);
	protocol.addDoCommand("Move",
		[](int param_c, char **param_v, long *result)
		{
			if (param_c == 1)
			{
				long t = atoi(param_v[0]);
				if (t >= 0 && t < 5000)
				{
					state_m.start_moveto(t);
					return true;
				}
			}
			return false;
		},
		[](int *error_code, long *parameter)
		{
			if (state_m.get_state() > BarBotState_t::Error)
			{
				(*error_code) = state_m.get_state();
				(*parameter) = 0; //error code sensefull??
				state_m.reset_error();
				return CommandStatus_t::Error;
			}
			else if (state_m.get_state() == BarBotState_t::Idle)
				return CommandStatus_t::Done;
			else
				return CommandStatus_t::Running;
		}
	);
	protocol.addSetCommand("PlatformLED",
		[](int param_c, char **param_v, long *result)
		{
			if (param_c == 1)
			{
				long a = atoi(param_v[0]);
				if (a >= 0 && a < 10)
				{
					state_m.start_set_balance_LED(a);
					//Wait blocking!
					while (true)
					{
						if (state_m.get_state() == BarBotState_t::Idle)
						{
							(*result) = state_m.get_ping_result();
							return true;
						}
						else if (state_m.get_state() == BarBotState_t::SetBalanceLED)
						{
							//wait
							yield();
						}
						else
						{
							(*result) = -state_m.get_state();
							state_m.reset_error();
							Serial.println(state_m.get_state());
							return false;
						}
					}
				}
			}
			return false;
		}
	);
	protocol.addSetCommand("SetSpeed",
		[](int param_c, char **param_v, long *result)
		{
			if (param_c == 1)
			{
				long s = atoi(param_v[0]);
				if (s > 0 && s < 5000)
				{
					state_m.set_max_speed(s);
					return true;
				}
			}
			return false;
		}
	);
	protocol.addSetCommand("SetAccel",
		[](int param_c, char **param_v, long *result)
		{
			if (param_c == 1)
			{
				long a = atoi(param_v[0]);
				if (a > 0 && a < 5000)
				{
					state_m.set_max_accel(a);
					return true;
				}
			}
			return false;
		}
	);
	protocol.addSetCommand("SetBalanceCalibration",
		[](int param_c, char **param_v, long *result)
		{
			if (param_c == 1)
			{
				long cal = atol(param_v[0]);
				if (cal != 0)
				{
					balance.setCalibration(cal);
					return true;
				}
			}
			return false;
		}
	);
	protocol.addSetCommand("SetBalanceOffset",
		[](int param_c, char **param_v, long *result)
		{
			if (param_c == 1)
			{
				long offset = atol(param_v[0]);
				balance.setOffset(offset);
				return true;
			}
			return false;
		}
	);
	protocol.addSetCommand("SetPumpPower",
		[](int param_c, char **param_v, long *result)
		{
			if (param_c == 1)
			{
				long a = atoi(param_v[0]);
				if (a > 0 && a <= 100)
				{
					state_m.set_pump_power(a);
					return true;
				}
			}
			return false;
		}
	);
	protocol.addSetCommand("SetLED",
		[](int param_c, char **param_v, long *result)
		{
			if (param_c == 1)
			{
				long a = atoi(param_v[0]);
				if (a >= 0 && a < 10)
				{
					LEDContr.setType(a);
					return true;
				}
			}
			return false;
		}
	);
	protocol.addGetCommand("IsIdle",
		[](int param_c, char **param_v, long *result)
		{
			(*result) = state_m.get_state() == BarBotState_t::Idle;
			return true;
		}
	);
	protocol.addGetCommand("GetFirmwareVersion",
		[](int param_c, char **param_v, long *result)
		{
			(*result) = firmwareVersionToLong(FIRMWARE_VERSION);
			return true;
		}
	);
	protocol.addGetCommand("GetWeight",
		[](int param_c, char **param_v, long *result)
		{
			(*result) = (long)balance.getWeight();
			return true;
		}
	);
	protocol.addGetCommand("HasGlas",
		[](int param_c, char **param_v, long *result)
		{
			(*result) = balance.getWeight() > GLASS_WEIGHT_MIN;
			return true;
		}
	);
	protocol.addGetCommand("GetConnectedBoards",
		[](int param_c, char **param_v, long *result)
		{
			state_m.start_ping_all();
			//Wait blocking!
			while (true)
			{
				if (state_m.get_state() == BarBotState_t::Idle)
				{
					(*result) = state_m.get_ping_result();
					return true;
				}
				else if (state_m.get_state() == BarBotState_t::PingAll)
				{
					//wait
					yield();
				}
				else
				{
					(*result) = -state_m.get_state();
					state_m.reset_error();
					Serial.println(state_m.get_state());
					return false;
				}
			}
		}
	);
}
