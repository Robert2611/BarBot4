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

// Names, parameter counts and ranges come from the protocol spec
// (protocol/protocol.yaml, generated into ProtocolSpec.h). This file keeps
// what each command does.
static_assert(PROTOCOL_DRAFT_PORT_MAX == DRAFT_PORTS_COUNT - 1, "Draft must accept every port");
static_assert(PROTOCOL_CLEAN_PORT_MAX == DRAFT_PORTS_COUNT - 1, "Clean must accept every port");

// whether value lies in [min, max]
static bool inRange(long value, long min, long max)
{
	return value >= min && value <= max;
}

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
	protocol.addDoCommand(PROTOCOL_CMD_DELAY,
		[](int param_c, char **param_v, long *result)
		{
			if (param_c == PROTOCOL_DELAY_PARAM_COUNT)
			{
				long t = atoi(param_v[0]);
				if (inRange(t, PROTOCOL_DELAY_DURATION_MIN, PROTOCOL_DELAY_DURATION_MAX))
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
	protocol.addDoCommand(PROTOCOL_CMD_DRAFT,
		[](int param_c, char **param_v, long *result)
		{
			if (param_c == PROTOCOL_DRAFT_PARAM_COUNT)
			{
				long i = atoi(param_v[0]);
				long w = atoi(param_v[1]);
				if (inRange(i, PROTOCOL_DRAFT_PORT_MIN, PROTOCOL_DRAFT_PORT_MAX) &&
					inRange(w, PROTOCOL_DRAFT_WEIGHT_MIN, PROTOCOL_DRAFT_WEIGHT_MAX))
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
	protocol.addDoCommand(PROTOCOL_CMD_CRUSH,
		[](int param_c, char **param_v, long *result)
		{
			if (param_c == PROTOCOL_CRUSH_PARAM_COUNT)
			{
				long w = atoi(param_v[0]);
				if (inRange(w, PROTOCOL_CRUSH_WEIGHT_MIN, PROTOCOL_CRUSH_WEIGHT_MAX))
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
	protocol.addDoCommand(PROTOCOL_CMD_SUGAR,
		[](int param_c, char **param_v, long *result)
		{
			if (param_c == PROTOCOL_SUGAR_PARAM_COUNT)
			{
				long w = atoi(param_v[0]);
				if (inRange(w, PROTOCOL_SUGAR_WEIGHT_MIN, PROTOCOL_SUGAR_WEIGHT_MAX))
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
	protocol.addDoCommand(PROTOCOL_CMD_MIX,
		[](int param_c, char **param_v, long *result)
		{
			if (param_c == PROTOCOL_MIX_PARAM_COUNT)
			{
				long d = atol(param_v[0]);
				if (d >= PROTOCOL_MIX_DURATION_MIN)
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
	protocol.addDoCommand(PROTOCOL_CMD_CLEAN,
		[](int param_c, char **param_v, long *result)
		{
			if (param_c == PROTOCOL_CLEAN_PARAM_COUNT)
			{
				long index = atoi(param_v[0]);
				long time = atoi(param_v[1]);
				if (inRange(index, PROTOCOL_CLEAN_PORT_MIN, PROTOCOL_CLEAN_PORT_MAX) &&
					inRange(time, PROTOCOL_CLEAN_DURATION_MIN, PROTOCOL_CLEAN_DURATION_MAX))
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
	protocol.addDoCommand(PROTOCOL_CMD_STRAW,
		[](int param_c, char **param_v, long *result)
		{
			if (param_c == PROTOCOL_STRAW_PARAM_COUNT)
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
	protocol.addDoCommand(PROTOCOL_CMD_HOME,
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
	protocol.addDoCommand(PROTOCOL_CMD_MOVE,
		[](int param_c, char **param_v, long *result)
		{
			if (param_c == PROTOCOL_MOVE_PARAM_COUNT)
			{
				long t = atoi(param_v[0]);
				if (inRange(t, PROTOCOL_MOVE_POSITION_MIN, PROTOCOL_MOVE_POSITION_MAX))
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
	protocol.addSetCommand(PROTOCOL_CMD_PLATFORM_LED,
		[](int param_c, char **param_v, long *result)
		{
			if (param_c == PROTOCOL_PLATFORM_LED_PARAM_COUNT)
			{
				long a = atoi(param_v[0]);
				if (inRange(a, PROTOCOL_PLATFORM_LED_MODE_MIN, PROTOCOL_PLATFORM_LED_MODE_MAX))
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
	protocol.addSetCommand(PROTOCOL_CMD_SET_SPEED,
		[](int param_c, char **param_v, long *result)
		{
			if (param_c == PROTOCOL_SET_SPEED_PARAM_COUNT)
			{
				long s = atoi(param_v[0]);
				if (inRange(s, PROTOCOL_SET_SPEED_SPEED_MIN, PROTOCOL_SET_SPEED_SPEED_MAX))
				{
					state_m.set_max_speed(s);
					return true;
				}
			}
			return false;
		}
	);
	protocol.addSetCommand(PROTOCOL_CMD_SET_ACCEL,
		[](int param_c, char **param_v, long *result)
		{
			if (param_c == PROTOCOL_SET_ACCEL_PARAM_COUNT)
			{
				long a = atoi(param_v[0]);
				if (inRange(a, PROTOCOL_SET_ACCEL_ACCELERATION_MIN, PROTOCOL_SET_ACCEL_ACCELERATION_MAX))
				{
					state_m.set_max_accel(a);
					return true;
				}
			}
			return false;
		}
	);
	protocol.addSetCommand(PROTOCOL_CMD_SET_BALANCE_CALIBRATION,
		[](int param_c, char **param_v, long *result)
		{
			if (param_c == PROTOCOL_SET_BALANCE_CALIBRATION_PARAM_COUNT)
			{
				long cal = atol(param_v[0]);
				if (cal != 0) // nonzero in the spec
				{
					balance.setCalibration(cal);
					return true;
				}
			}
			return false;
		}
	);
	protocol.addSetCommand(PROTOCOL_CMD_SET_BALANCE_OFFSET,
		[](int param_c, char **param_v, long *result)
		{
			if (param_c == PROTOCOL_SET_BALANCE_OFFSET_PARAM_COUNT)
			{
				long offset = atol(param_v[0]);
				balance.setOffset(offset);
				return true;
			}
			return false;
		}
	);
	protocol.addSetCommand(PROTOCOL_CMD_SET_PUMP_POWER,
		[](int param_c, char **param_v, long *result)
		{
			if (param_c == PROTOCOL_SET_PUMP_POWER_PARAM_COUNT)
			{
				long a = atoi(param_v[0]);
				if (inRange(a, PROTOCOL_SET_PUMP_POWER_POWER_MIN, PROTOCOL_SET_PUMP_POWER_POWER_MAX))
				{
					state_m.set_pump_power(a);
					return true;
				}
			}
			return false;
		}
	);
	protocol.addSetCommand(PROTOCOL_CMD_SET_LED,
		[](int param_c, char **param_v, long *result)
		{
			if (param_c == PROTOCOL_SET_LED_PARAM_COUNT)
			{
				long a = atoi(param_v[0]);
				if (inRange(a, PROTOCOL_SET_LED_MODE_MIN, PROTOCOL_SET_LED_MODE_MAX))
				{
					LEDContr.setType(a);
					return true;
				}
			}
			return false;
		}
	);
	protocol.addGetCommand(PROTOCOL_CMD_IS_IDLE,
		[](int param_c, char **param_v, long *result)
		{
			(*result) = state_m.get_state() == BarBotState_t::Idle;
			return true;
		}
	);
	protocol.addGetCommand(PROTOCOL_CMD_GET_FIRMWARE_VERSION,
		[](int param_c, char **param_v, long *result)
		{
			(*result) = firmwareVersionToLong(FIRMWARE_VERSION);
			return true;
		}
	);
	protocol.addGetCommand(PROTOCOL_CMD_GET_WEIGHT,
		[](int param_c, char **param_v, long *result)
		{
			(*result) = (long)balance.getWeight();
			return true;
		}
	);
	protocol.addGetCommand(PROTOCOL_CMD_HAS_GLAS,
		[](int param_c, char **param_v, long *result)
		{
			(*result) = balance.getWeight() > GLASS_WEIGHT_MIN;
			return true;
		}
	);
	protocol.addGetCommand(PROTOCOL_CMD_GET_CONNECTED_BOARDS,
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
