# Rules and examples

Each row has one [Blood example](model_tests.blood) with the same number.

## Plugging in and changing the policy

| Example | What happens | Where |
| --- | --- | --- |
| C01 | With no policy file, the limit is 80% and passthrough is off. A confirmed unplugged start marks the service ready without arming the charger timer. | [bird-powerstate.c][power] `reload_settings`, `charge_tick`, `update_charger` |
| C02 | Plugging in applies the policy and starts a check every ten seconds. The service writes the charger control only when its decision differs from the live setting. | [bird-powerstate.c][power] `run`, `charge_tick`, `update_charger`, `charger_control` |
| C03 | While connected, a changed percentage triggers a check immediately. At a limit below 100%, reaching the limit inhibits charging. The same percentage alone needs no new check. | [bird-powerstate.c][power] `gauge_changed`, `run`, `update_charger`<br>[bird-battery-policy.h][policy] `charge_enabled` |
| C04 | One point below the limit, keep the previous decision. The same reading can mean either charging allowed or charging paused. | [bird-battery-policy.h][policy] `charge_enabled` |
| C05 | Two or more points below the limit, allow charging again when passthrough is off and the driver permits it. | [bird-battery-policy.h][policy] `charge_enabled`<br>[bird-powerstate.c][power] `update_charger`<br>[axp717-charge.h][gate] `axp717_charge` |
| C06 | With no remembered decision, use the live charger control as the previous choice. | [bird-powerstate.c][power] `charger_control`, `update_charger` |
| C07 | A 100% limit asks for automatic charging even at 100%, unless passthrough is on. | [bird-battery-policy.h][policy] `charge_enabled` |
| C08 | The menu cycles from 50% through 100% in five-point steps. It stores limit and passthrough together. The service reads a saved edit and checks again. | [bird-launcher.c][launcher] `next_setting_value`, `write_setting`<br>[bird-powerstate.c][power] `settings_changed`, `reload_settings`, `run` |
| C09 | Passthrough inhibits charging at any percentage. Turning it off reapplies the saved limit. | [bird-battery-policy.h][policy] `charge_enabled`<br>[bird-launcher.c][launcher] `next_setting_value`<br>[bird-powerstate.c][power] `update_charger` |

## USB input

| Example | What happens | Where |
| --- | --- | --- |
| C10 | Above the limit with passthrough off, save this attachment's budget and lower input to 100 mA. A later reading at that minimum keeps the saved value. | [bird-powerstate.c][power] `update_charger`, `apply_input` |
| C11 | At the limit the service can restore the saved input with a healthy connection. Charging itself stays paused. | [bird-powerstate.c][power] `apply_input`, `healthy_input`, `update_charger`<br>[bird-battery-policy.h][policy] `charge_enabled` |
| C12 | Passthrough also requests normal USB input above the limit. It still inhibits charging. | [bird-powerstate.c][power] `update_charger`, `apply_input`<br>[bird-battery-policy.h][policy] `charge_enabled` |
| C13 | Unplugging clears the saved input budget and stops the powered timer. The last charging decision survives for the next attachment. | [bird-powerstate.c][power] `disconnected`, `charge_tick`, `update_charger` |
| C14 | A configured birdlink with a 500 mA budget caps a higher live limit and any larger value waiting to be restored. | [bird-powerstate.c][power] `data_link`, `apply_input` |
| C15 | If the initial reading is 100 mA with no saved budget, two healthy observations at least ten seconds apart can raise it to 500 mA. This needs the configured link or a detected charger with no negotiating host. | [bird-powerstate.c][power] `apply_input`, `charger_detected`, `healthy_input` |
| C16 | While the host negotiates, restoring a saved input limit waits for a usable connection. | [bird-powerstate.c][power] `data_link`, `apply_input` |

## The gauge and the display

| Example | What happens | Where |
| --- | --- | --- |
| C17 | A health alert also prompts a check at the same percentage. A reported charge fault overrides a request to enable. A later clear reading allows a new decision. | [bird-powerstate.c][power] `gauge_changed`, `update_charger`<br>[axp717-charge.h][gate] `axp717_charge` |
| C18 | The launcher shows charging when battery status says Charging. It does not infer that from USB or the enable bit. | [bird-launcher.c][launcher] `read_charging_state`, `service_power_poll_event` |
| C19 | The low light turns red at or below its threshold, normally 35%. It stays red one point above it. The cable does not choose the color. | [bird-powerstate.c][power] `low_percent`, `refresh_power_state`, `show_light` |

## Shutdown and the next start

| Example | What happens | Where |
| --- | --- | --- |
| C20 | At orderly shutdown the target is 4000 mV for passthrough or limits through 85%, 4100 for 90 or 95%, and 4200 for 100%. | [bird-battery-policy.h][policy] `off_charge_uv`<br>[bird-powerstate.c][power] `charge_stop`, `lower_charge_voltage` |
| C21 | If the cell reads more than 120 mV above the target, try the next 100 mV step. The shutdown path only lowers the existing setting. | [bird-powerstate.c][power] `lower_charge_voltage` |
| C22 | At startup the service requests 4200 mV if the setting is lower. It checks on later ticks until it reads back the full setting. | [bird-powerstate.c][power] `restore_charge_voltage`, `charge_tick` |

[power]: ../../launcher/bird-powerstate.c
[policy]: ../../launcher/bird-battery-policy.h
[gate]: ../../tools/system/axp717-charge.h
[launcher]: ../../launcher/bird-launcher.c
