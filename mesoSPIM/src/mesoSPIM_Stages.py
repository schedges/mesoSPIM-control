'''
mesoSPIM Stage classes
======================
'''
import time
import logging
from PyQt5 import QtCore
#from .mesoSPIM_State import mesoSPIM_StateSingleton
logger = logging.getLogger(__name__)


class mesoSPIM_Stage(QtCore.QObject):
    '''
    DemoStage for a mesoSPIM microscope

    It is expected that the parent class has the following signals:
        sig_move_relative = pyqtSignal(dict)
        sig_move_relative_and_wait_until_done = pyqtSignal(dict)
        sig_move_absolute = pyqtSignal(dict)
        sig_move_absolute_and_wait_until_done = pyqtSignal(dict)
        sig_zero = pyqtSignal(list)
        sig_unzero = pyqtSignal(list)
        sig_stop_movement = pyqtSignal()

    Also contains a QTimer that regularily sends position updates, e.g
    during the execution of movements.
    '''

    sig_position = QtCore.pyqtSignal(dict)
    sig_status_message = QtCore.pyqtSignal(str)
    sig_pause = QtCore.pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__()
        self.parent = parent # 
        self.cfg = parent.cfg

        self.state = self.parent.state # the mesoSPIM_StateSingleton() instance

        ''' The movement signals are emitted by the mesoSPIM_Core, which in turn
        instantiates the mesoSPIM_Serial object, both (must be) running in the same Core thread.

        Therefore, the signals are emitted by the parent of the parent, which
        is slightly confusing and dirty.
        '''
        self.parent.sig_stop_movement.connect(self.stop)
        self.parent.sig_zero_axes.connect(self.zero_axes)
        self.parent.sig_unzero_axes.connect(self.unzero_axes)
        self.parent.sig_load_sample.connect(self.load_sample)
        self.parent.sig_unload_sample.connect(self.unload_sample)
        self.parent.sig_center_sample.connect(self.center_sample)

        self.pos_timer = QtCore.QTimer(self)
        self.pos_timer.timeout.connect(self.report_position)
        self.pos_timer.start(100) # previously 50, which is unnecessary fast

        '''Initial setting of all positions

        self.x_pos, self.y_pos etc are the true axis positions, no matter whether
        the stages are zeroed or not.
        '''
        self.x_pos = 0
        self.y_pos = 0
        self.z_pos = 0
        self.f_pos = 2500 # for testing purposes
        self.theta_pos = 0

        '''Internal (software) positions'''
        self.int_x_pos = 0
        self.int_y_pos = 0
        self.int_z_pos = 0
        self.int_f_pos = 0
        self.int_theta_pos = 0

        '''Create offsets

        It should be:

        int_x_pos = x_pos + int_x_pos_offset
        self.int_x_pos = self.x_pos + self.int_x_pos_offset

        OR

        x_pos = int_x_pos - int_x_pos_offset
        self.x_pos = self.int_x_pos - self.int_x_pos_offset

        '''
        self.int_x_pos_offset = 0
        self.int_y_pos_offset = 0
        self.int_z_pos_offset = 0
        self.int_f_pos_offset = 0
        self.int_theta_pos_offset = 0

        '''
        Setting movement limits: currently hardcoded

        Open question: Should these be in mm or microns?
        Answer: Microns for now....
        '''
        self.x_max = self.cfg.stage_parameters['x_max']
        self.x_min = self.cfg.stage_parameters['x_min']
        self.y_max = self.cfg.stage_parameters['y_max']
        self.y_min = self.cfg.stage_parameters['y_min']
        self.z_max = self.cfg.stage_parameters['z_max']
        self.z_min = self.cfg.stage_parameters['z_min']
        self.f_max = self.cfg.stage_parameters['f_max']
        self.f_min = self.cfg.stage_parameters['f_min']
        self.theta_max = self.cfg.stage_parameters['theta_max']
        self.theta_min = self.cfg.stage_parameters['theta_min']
        for deprecated_param in ('x_rot_position', 'y_rot_position', 'z_rot_position'):
            if deprecated_param in self.cfg.stage_parameters.keys():
                print(f"INFO: '{deprecated_param}' in 'stage_parameters' dictionary is deprecated and ignored. "
                      f"Update your config file to suppress these messages.")

    def create_position_dict(self):
        self.position_dict = {'x_pos': self.x_pos,
                              'y_pos': self.y_pos,
                              'z_pos': self.z_pos,
                              'f_pos': self.f_pos,
                              'theta_pos': self.theta_pos,
                              }
        self.state['position_absolute'] = self.position_dict

    def create_internal_position_dict(self):
        self.int_position_dict = {'x_pos': self.int_x_pos,
                                  'y_pos': self.int_y_pos,
                                  'z_pos': self.int_z_pos,
                                  'f_pos': self.int_f_pos,
                                  'theta_pos': self.int_theta_pos,
                                  }

    @QtCore.pyqtSlot()
    def report_position(self):
        self.create_position_dict()

        self.int_x_pos = self.x_pos + self.int_x_pos_offset
        self.int_y_pos = self.y_pos + self.int_y_pos_offset
        self.int_z_pos = self.z_pos + self.int_z_pos_offset
        self.int_f_pos = self.f_pos + self.int_f_pos_offset
        self.int_theta_pos = self.theta_pos + self.int_theta_pos_offset

        self.create_internal_position_dict()
        self.state['position'] = self.int_position_dict
        self.sig_position.emit(self.int_position_dict)

    @QtCore.pyqtSlot(dict)
    def move_relative(self, sdict, wait_until_done=False):
        if 'x_rel' in sdict:
            self.x_pos = self.x_pos + sdict['x_rel']
            print(f"INFO: x_pos = {self.x_pos}")

        if 'y_rel' in sdict:
            self.y_pos = self.y_pos + sdict['y_rel']
            print(f"INFO: y_pos = {self.y_pos}")

        if 'z_rel' in sdict:
            self.z_pos = self.z_pos + sdict['z_rel']
            print(f"INFO: z_pos = {self.z_pos}")

        if 'theta_rel' in sdict:
            self.theta_pos = self.theta_pos + sdict['theta_rel']
            print(f"INFO: theta_pos = {self.theta_pos}")

        if 'f_rel' in sdict:
            self.f_pos = self.f_pos + sdict['f_rel']
            print(f"INFO: f_pos = {self.f_pos}")

        if wait_until_done is True:
            self.state['moving_to_target'] = True
            time.sleep(0.1)
            self.report_position()
            self.state['moving_to_target'] = False

    @QtCore.pyqtSlot(dict)
    def move_absolute(self, dict, wait_until_done=False, use_internal_position=True):
        if use_internal_position is True:
            x_offset = self.int_x_pos_offset
            y_offset = self.int_y_pos_offset
            z_offset = self.int_z_pos_offset
            f_offset = self.int_f_pos_offset
            theta_offset = self.int_theta_pos_offset
        else:
            x_offset = 0
            y_offset = 0
            z_offset = 0
            f_offset = 0
            theta_offset = 0
        if 'x_abs' in dict:
            x_abs = dict['x_abs'] - x_offset
            self.x_pos = x_abs
            print(f"INFO: x_pos = {self.x_pos}")

        if 'y_abs' in dict:
            y_abs = dict['y_abs'] - y_offset
            self.y_pos = y_abs
            print(f"INFO: y_pos = {self.y_pos}")

        if 'z_abs' in dict:
            z_abs = dict['z_abs'] - z_offset
            self.z_pos = z_abs
            print(f"INFO: z_pos = {self.z_pos}")

        if 'f_abs' in dict:
            f_abs = dict['f_abs'] - f_offset
            self.f_pos = f_abs
            if self.f_min < f_abs < self.f_max:
                logger.debug('Moving to f_abs: %s' % f_abs)
                time.sleep(0.2)
            else:
                msg = f' f_abs={f_abs} absolute movement stopped: F motion limits ({self.f_min},{self.f_max}) would be reached!'
                self.sig_status_message.emit(msg)
                logger.debug(msg)

        if 'theta_abs' in dict:
            theta_abs = dict['theta_abs'] - theta_offset
            self.theta_pos = theta_abs
            print(f"INFO: theta_pos = {self.theta_pos}")

        if wait_until_done is True:
            self.state['moving_to_target'] = True
            time.sleep(1)
            self.report_position()
            self.state['moving_to_target'] = False
            msg = 'Demo stage move (wait_until_done is True) complete'
            print(msg); logger.debug(msg)

    @QtCore.pyqtSlot()
    def stop(self):
        self.sig_status_message.emit('Stopped')

    def zero_axes(self, list):
        for axis in list:
            try:
                exec('self.int_' + axis + '_pos_offset = -self.' + axis + '_pos') # update the position offset
            except:
                logger.info('Zeroing of axis: ', axis, 'failed')

    def unzero_axes(self, list):
        for axis in list:
            try:
                exec('self.int_' + axis + '_pos_offset = 0') # zero the position offset
            except:
                logger.info('Unzeroing of axis: ', axis, 'failed')

    def load_sample(self):
        self.y_pos = self.cfg.stage_parameters['y_load_position']

    def unload_sample(self):
        self.y_pos = self.cfg.stage_parameters['y_unload_position']    
        
    def center_sample(self):
        if 'x_center_position' in self.cfg.stage_parameters.keys():
            self.x_center = self.cfg.stage_parameters['x_center_position']
            self.move_absolute({'x_abs': self.x_center}, wait_until_done=False, use_internal_position=False)
        else:
            self.x_center = self.x_pos
            msg = 'Centering X position not defined in config file'
            logger.info(msg); print(msg)
        if 'z_center_position' in self.cfg.stage_parameters.keys():
            self.z_center = self.cfg.stage_parameters['z_center_position']
            self.move_absolute({'z_abs': self.z_center}, wait_until_done=False, use_internal_position=False)
        else:
            self.z_center = self.z_pos
            msg = 'Centering Z position not defined in config file'
            logger.info(msg); print(msg)


class mesoSPIM_DemoStage(mesoSPIM_Stage):
    def __init__(self, parent=None):
        super().__init__(parent)

class mesoSPIM_ASI_Tiger_Stage(mesoSPIM_Stage):
    '''
    It is expected that the parent class has the following signals:
        sig_move_relative = pyqtSignal(dict)
        sig_move_relative_and_wait_until_done = pyqtSignal(dict)
        sig_move_absolute = pyqtSignal(dict)
        sig_move_absolute_and_wait_until_done = pyqtSignal(dict)
        sig_zero = pyqtSignal(list)
        sig_unzero = pyqtSignal(list)
        sig_stop_movement = pyqtSignal()

    Also contains a QTimer that regularily sends position updates, e.g
    during the execution of movements.
    '''
    sig_pause = QtCore.pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.parent = parent
        self.state = self.parent.state  # mesoSPIM_StateSingleton()
        from .devices.stages.asi.asicontrol import StageControlASITiger
        
        ''' Setting up the ASI stages '''
        self.asi_parameters = self.cfg.asi_parameters
        self.mesoSPIM2ASIdict = self.asi_parameters['stage_assignment'] # converts mesoSPIM stage to ASI stage designation
        # self.ASI2mesoSPIMdict = {self.mesoSPIM2ASIdict[item] : item for item in self.mesoSPIM2ASIdict} # converts ASI stage designation to mesoSPIM

        self.ttl_cards = self.asi_parameters['ttl_cards']
        self.asi_stages = StageControlASITiger(self.asi_parameters)
        self.asi_stages.sig_pause.connect(self.pause)

        assert hasattr(self.cfg, 'asi_parameters'), "Config file with stage 'TigerASI' must have 'asi_parameters' dict."
        self.ttl_motion_enabled_during_acq = self.cfg.asi_parameters['ttl_motion_enabled']
        self.ttl_motion_currently_enabled = False
        self.enable_ttl_motion(False)
        self.set_speed_from_config()
        self.pos_timer.setInterval(250)
        logger.info('ASI stages initialized')
        
    def __del__(self):
        try:
            self.asi_stages.close()
        except:
            pass

    def set_speed_from_config(self):
        if hasattr(self.cfg, 'asi_parameters') and 'speed' in self.cfg.asi_parameters.keys():
            command = 'S'
            for axis, speed in self.cfg.asi_parameters['speed'].items():
                if self.asi_stages.axis_in_config_check(axis):
                    command += ' ' + axis + '=' + str(speed)
                else:
                    logger.error(f'Axis {axis} not in the axes list, check config file for ASI stages')
            command += '\r'
            self.asi_stages._send_command(command.encode('ascii'))
        else:
            print("INFO: 'speed' not found in config file, 'asi_parameters' dictionary, using default values.")

    @QtCore.pyqtSlot(bool)
    def pause(self, boolean):
        state = self.state['state']
        if state == 'run_selected_acquisition' or state == 'run_acquisition_list':
            self.sig_pause.emit(boolean)

    @QtCore.pyqtSlot(dict)
    def log_slice(self, dictionary):
        slice = dictionary['current_image_in_acq']
        self.asi_stages.current_z_slice = slice

    def report_position(self):
        position_dict = self.asi_stages.read_position()
        if position_dict is not None:
            self.x_pos = position_dict[self.mesoSPIM2ASIdict['x']]
            self.y_pos = position_dict[self.mesoSPIM2ASIdict['y']]
            self.z_pos = position_dict[self.mesoSPIM2ASIdict['z']]
            self.f_pos = position_dict[self.mesoSPIM2ASIdict['f']]
            self.theta_pos = position_dict[self.mesoSPIM2ASIdict['theta']]

            self.create_position_dict()

            self.int_x_pos = self.x_pos + self.int_x_pos_offset
            self.int_y_pos = self.y_pos + self.int_y_pos_offset
            self.int_z_pos = self.z_pos + self.int_z_pos_offset
            self.int_f_pos = self.f_pos + self.int_f_pos_offset
            self.int_theta_pos = self.theta_pos + self.int_theta_pos_offset

            self.create_internal_position_dict()
            self.sig_position.emit(self.int_position_dict)

    def move_relative(self, sdict, wait_until_done=False):
        ''' ASI move relative method
        Lots of implementation details in here, should be replaced by a facade
        '''
        motion_dict = {}
        if not self.ttl_motion_currently_enabled:
            if 'x_rel' in sdict:
                x_rel = sdict['x_rel']
                if self.x_min < self.x_pos + x_rel < self.x_max:
                    motion_dict.update({self.mesoSPIM2ASIdict['x'] : round(x_rel, 1)})
                else:
                    self.sig_status_message.emit('Relative movement stopped: X Motion limit would be reached!')

            if 'y_rel' in sdict:
                y_rel = sdict['y_rel']
                if self.y_min < self.y_pos + y_rel < self.y_max:
                    motion_dict.update({self.mesoSPIM2ASIdict['y'] : round(y_rel, 1)})
                else:
                    self.sig_status_message.emit('Relative movement stopped: Y Motion limit would be reached!')

            if 'z_rel' in sdict:
                z_rel = sdict['z_rel']
                print(
                    f"Z LIMIT DEBUG: z_pos={self.z_pos}, "
                    f"z_rel={z_rel}, "
                    f"target={self.z_pos + z_rel}, "
                    f"z_min={self.z_min}, "
                    f"z_max={self.z_max}"
                )
                if self.z_min < self.z_pos + z_rel < self.z_max:
                    motion_dict.update({self.mesoSPIM2ASIdict['z'] : round(z_rel, 1)})
                else:
                    self.sig_status_message.emit('Relative movement stopped: z Motion limit would be reached!')
            
            if 'theta_rel' in sdict:
                theta_rel = sdict['theta_rel']
                if self.theta_min < self.theta_pos + theta_rel < self.theta_max:
                    ''' 1° equals 1000 cts'''
                    motion_dict.update({self.mesoSPIM2ASIdict['theta'] : round(float(theta_rel)*10)/10})
                else:
                    self.sig_status_message.emit('Relative movement stopped: theta Motion limit would be reached!')

            if 'f_rel' in sdict:
                f_rel = sdict['f_rel']
                if self.f_min < self.f_pos + f_rel < self.f_max:
                    motion_dict.update({self.mesoSPIM2ASIdict['f'] : round(f_rel, 1)})
                else:
                    self.sig_status_message.emit('Relative movement stopped: f Motion limit would be reached!')

            if motion_dict != {}:
                self.asi_stages.move_relative(motion_dict)

            if wait_until_done:
                self.asi_stages.wait_until_done()
    
    def move_absolute(self, dict, wait_until_done=False, use_internal_position=True):
        '''
        ASI move absolute method

        Lots of implementation details in here, should be replaced by a facade
        '''
        if use_internal_position is True:
            x_offset = self.int_x_pos_offset
            y_offset = self.int_y_pos_offset
            z_offset = self.int_z_pos_offset
            f_offset = self.int_f_pos_offset
            theta_offset = self.int_theta_pos_offset
        else:
            x_offset = 0
            y_offset = 0
            z_offset = 0
            f_offset = 0
            theta_offset = 0
        motion_dict = {}
        if 'x_abs' in dict:
            x_abs = dict['x_abs'] - x_offset
            if self.x_min < x_abs < self.x_max:
                motion_dict.update({self.mesoSPIM2ASIdict['x'] : round(x_abs, 1)})
            else:
                logger.error(f"The x-move is outside of min-max range, check your config file, 'x_min' and 'x_max'.")

        if 'y_abs' in dict:
            y_abs = dict['y_abs'] - y_offset
            if self.y_min < y_abs < self.y_max:
                motion_dict.update({self.mesoSPIM2ASIdict['y'] : round(y_abs, 1)})
            else:
                logger.error(f"The y-move is outside of min-max range, check your config file, 'y_min' and 'y_max'.")
                    
        if 'z_abs' in dict:
            z_abs = dict['z_abs'] - z_offset
            if self.z_min < z_abs < self.z_max:
                motion_dict.update({self.mesoSPIM2ASIdict['z'] : round(z_abs, 1)})
            else:
                logger.error(f"The z-move is outside of min-max range, check your config file, 'z_min' and 'z_max'.")

        if 'f_abs' in dict:
            f_abs = dict['f_abs'] - f_offset
            if self.f_min < f_abs < self.f_max:
                motion_dict.update({self.mesoSPIM2ASIdict['f'] : round(f_abs, 1)})
            else:
                logger.error(f"The f-move is outside of min-max range, check your config file, 'f_min' and 'f_max'.")

        if 'theta_abs' in dict:
            theta_abs = dict['theta_abs'] - theta_offset
            if self.theta_min < theta_abs < self.theta_max:
                ''' 1° equals 1000 cts'''
                motion_dict.update({self.mesoSPIM2ASIdict['theta'] : round(float(theta_abs)*10)/10})
            else:
                logger.error(f"The theta-move is outside of min-max range, check your config file, 'theta_min' and 'theta_max'.")

        if motion_dict:
            self.asi_stages.move_absolute(motion_dict)
        
        if wait_until_done is True:
            self.asi_stages.wait_until_done()
        
    def stop(self):
        self.asi_stages.stop()

    def load_sample(self):
        y_abs = self.cfg.stage_parameters['y_load_position']
        self.move_absolute({'y_abs':round(y_abs)})

    def unload_sample(self):
        y_abs = self.cfg.stage_parameters['y_unload_position']
        self.move_absolute({'y_abs':round(y_abs)})

    def enable_ttl_motion(self, boolean):
        if self.ttl_motion_enabled_during_acq:
            self.asi_stages.enable_ttl_mode(self.ttl_cards, boolean)
            self.ttl_motion_currently_enabled = boolean
            logger.info('TTL Motion currently enabled: '+str(boolean))
            self.state['ttl_movement_enabled_during_acq'] = boolean
        