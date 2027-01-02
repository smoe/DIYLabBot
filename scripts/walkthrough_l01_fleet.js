/* Evaluate the checked independent tracks in the local L01 frame (mm, radians). */
(function (global) {
  'use strict';

  function create(data) {
    const {definition, fleet, traffic} = data;
    const {duration_s, tracks, missions} = fleet;
    if (!Number.isFinite(duration_s) || duration_s <= 0 || duration_s !== traffic.duration_s ||
        tracks.length !== 3 || missions.length !== tracks.length || traffic.trajectories.length !== tracks.length ||
        tracks.some((track, i) => track.id !== missions[i].id || track.id !== traffic.trajectories[i].id ||
          track.complete_s > duration_s || !track.phases.length)) {
      throw Error('Inconsistent L01 vehicle tracks, mission order or clock.');
    }

    /*__L01_KERNELS__*/

    function sample(time_s) {
      if (!Number.isFinite(time_s)) throw Error('Expected finite L01 model time.');
      time_s = Math.max(0, Math.min(time_s, duration_s));
      const state = independentSnapshot(time_s);
      // The workcell's transform function consumes the first car as its primary
      // state and takes every other actor from that same traffic snapshot.
      const trafficActive = true, trafficSnapshot = () => state;
      /*__L01_TRANSFORMS__*/
      const matrices = transforms({car: state.poses[0], cargo: state.owners[0], joints: state.joints});
      matrices[300] = tr([...state.person, 0]);
      return {...state, time_s, matrices};
    }

    return {duration_s, sample};
  }

  global.WalkthroughL01Fleet = {create};
})(globalThis);
